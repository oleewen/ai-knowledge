"""Schema 2 的只读求解与精确复现。身份使用 (kind, name)，根值为契约区间或 None。
source 是调用方信任的仓库标识，snapshot 是不可变快照标识。所有摘要均针对输入原始字节。
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import re

from modules.core.development import packaging as pkg
from . import PackageResolveError


@dataclass(frozen=True)
class Candidate:
    """调用方负责从同一可信制品提取 manifest 和 SKILL.md，含技能文档时必须传入。
    Resolution 不解包，无法证明文件归属。锁分别固定制品和所提供文档的原始字节摘要。
    """
    source: str
    snapshot: str
    platform: str
    manifest: bytes
    artifact: bytes
    skill_md: bytes | None = None


@dataclass(frozen=True)
class CliCandidate:
    source: str
    snapshot: str
    platform: str
    name: str
    version: str
    artifact: bytes


@dataclass(frozen=True)
class Plan:
    lock: dict
    changes: dict
    joint: tuple


def _digest(raw):
    if not isinstance(raw, bytes) or not raw:
        raise ValueError("missing content")
    return sha256(raw).hexdigest()


def _record(candidate, context):
    if any(getattr(candidate, k) != v for k, v in context.items()):
        raise ValueError("source, snapshot or platform mismatch")
    data = pkg.parse_manifest(candidate.manifest)
    key = pkg.validate_v2(data)
    if key[0] == "skill" and "SKILL.md" in data["distribution"]["include"] and not candidate.skill_md:
        raise ValueError("missing SKILL.md")
    record = dict(cli=_cli_requirements(key, candidate.skill_md), kind=key[0], name=key[1],
                  version=data["version"], contract=data["contract"],
                  dependencies=data.get("dependencies", {}),
                  manifest_sha256=_digest(candidate.manifest),
                  artifact_sha256=_digest(candidate.artifact))
    if candidate.skill_md is not None:
        record["skill_md_sha256"] = _digest(candidate.skill_md)
    return key, record


def _catalog(candidates, context):
    pool = {}
    for item in candidates:
        key, record = _record(item, context)
        releases = pool.setdefault(key, {})
        if record["version"] in releases:
            raise ValueError(f"duplicate release: {key}")
        releases[record["version"]] = record
    return pool


def _key(row):
    return pkg.identity(row["kind"], row["name"])


_RETIRED = {
    ("skill", "agent-repair"),
    ("module", "platform/distribution/catalog"),
    ("module", "platform/distribution/bootstrap"),
    ("module", "platform/distribution/upgrade"),
}


def require_active(key):
    if key in _RETIRED:
        raise ValueError(f"包已退役，请重装原组合: {key[1]}")


def _order(roots, selected):
    ordered = []
    seen = set()

    def visit(key, path):
        require_active(key)
        if key in path:
            raise PackageResolveError(" -> ".join(k[1] for k in (*path, key)))
        if key in seen:
            return
        for name in sorted(selected[key]["dependencies"]):
            visit(("module", name), (*path, key))
        seen.add(key)
        ordered.append(selected[key])

    for root in sorted(roots):
        visit(root, ())
    return ordered


def _lock(context, roots, selected):
    return dict(schema=2, **context, roots=[
        dict(kind=k, name=n, constraint=roots[k, n]) for k, n in sorted(roots)
    ], packages=_order(roots, selected))


def solve(roots, candidates, *, source, snapshot, platform, installed=None, upgrade=(),
          cli=(), installed_cli=()):
    """合并已装根与新增需求。upgrade 指定必须升版的已装根。"""
    context = _context(source, snapshot, platform)
    pool = _catalog(candidates, context)
    if installed is not None:
        _validate(installed)
        if installed["source"] != source or installed["platform"] != platform:
            raise ValueError("installed context mismatch")
    tools = _tools(cli, context)
    reusable = set(installed_cli)
    preferred = {}
    if installed:
        for row in installed["packages"]:
            current = pool.get(_key(row), {}).get(row["version"])
            constraints = {k: v["constraint"] for k, v in row["cli"].items()}
            if current is not None and current != dict(row, cli=constraints):
                raise ValueError(f"installed release drift: {_key(row)}")
            for name, binding in row["cli"].items():
                version = binding["version"]
                digest = tools.get(name, {}).get(version)
                if digest is not None and digest != binding["artifact_sha256"]:
                    raise ValueError(f"installed CLI drift: {name} {version}")
                preferred[_key(row), name] = version
                reusable.add((name, version))
    previous = installed or {"packages": [], "roots": []}
    prior = {_key(p): p for p in previous["packages"]}
    old = {key: row["version"] for key, row in prior.items()}
    requirements = {_key(p): p["constraint"] for p in previous["roots"]}
    requirements.update(roots)
    upgrade = set(upgrade)
    if not requirements or not upgrade <= requirements.keys() & old.keys():
        raise ValueError("invalid roots or upgrade")
    pending = []
    for key in requirements:
        if not isinstance(key, tuple) or len(key) != 2:
            raise ValueError(f"invalid root identity: {key}")
        pkg.identity(*key)
    for key in sorted(requirements, key=lambda k: (k not in upgrade, k)):
        spec = requirements[key]
        if spec is not None:
            pkg.interval(spec)
        pending.append((key, spec, (key,)))

    best = failure = disjoint_failure = None
    score = None

    def search(todo, chosen, causes, joint, changes):
        nonlocal best, failure, disjoint_failure, score
        if score is not None and (joint, changes) >= score:
            return
        while todo:
            (key, spec, path), *rest = todo
            if key not in chosen:
                break
            if spec is not None and not pkg.satisfies(chosen[key]["contract"], spec):
                bounds = causes[key] + [(p, s) for k, s, p in todo if k == key and s]
                failure, disjoint = _conflict(bounds)
                # 回溯时保留已证实的空交集，避免被单个候选不匹配或缺包覆盖。
                if disjoint and disjoint_failure is None:
                    disjoint_failure = failure
                return
            if spec is not None:
                causes = {**causes, key: causes[key] + [(path, spec)]}
            todo = rest
        else:
            total = (joint, changes + len(old.keys() - chosen.keys()))
            if score is not None and total >= score:
                return
            try:
                best = _lock(context, requirements, chosen)
                score = total
            except PackageResolveError as exc:
                failure = exc
            return
        options = pool.get(key, {})
        versions = sorted(options, key=pkg.release, reverse=True)
        if key in upgrade:
            versions = [v for v in versions if pkg.release(v) > pkg.release(old[key])]
        else:
            versions.sort(key=lambda v: v != old.get(key))
        viable = False
        for version in versions:
            row = options[version]
            if spec is not None and not pkg.satisfies(row["contract"], spec):
                continue
            try:
                row = _bind(row, tools, reusable, preferred=preferred)
            except PackageResolveError as exc:
                viable = True
                failure = exc
                continue
            edges = [(("module", name), bound, (*path, ("module", name)))
                     for name, bound in sorted(row["dependencies"].items())]
            viable = True
            changed = key in old and key not in upgrade and (
                old[key] != version or prior[key]["cli"] != row["cli"])
            search(rest + edges, {**chosen, key: row},
                   {**causes, key: [(path, spec)] if spec else []},
                   joint + (changed and key in requirements), changes + changed)
            # 升级根优先最新可行发行，其余选择先减少联合根，再减少依赖变版。
            if best is not None and (key in upgrade or score == (joint, changes)):
                break
        if not viable:
            failure = PackageResolveError(_reason(path, spec))

    search(pending, {}, {}, 0, 0)
    if best is None:
        raise disjoint_failure or failure
    return _preview(previous, best, requirements, upgrade)


def _preview(previous, lock, requirements, upgrade):
    prior = {_key(row): row for row in previous["packages"]}
    old = {key: row["version"] for key, row in prior.items()}
    current = {_key(row): row for row in lock["packages"]}
    new = {key: row["version"] for key, row in current.items()}
    changes = {}
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) == new.get(key):
            before, after = prior[key]["cli"], current[key]["cli"]
            if before == after:
                continue
            reason = ", ".join(
                f"CLI {name} {before[name]['version']} -> {after[name]['version']}"
                for name in sorted(before) if before[name] != after[name])
        elif key in upgrade:
            reason = "请求升级"
        elif key not in new:
            reason = "不再可达"
        elif key in requirements:
            reason = "新增根"
            if key in prior:
                reason = "已装版本不在可行候选中"
                for name, spec in sorted(prior[key]["dependencies"].items()):
                    target = current.get(("module", name))
                    if target and not pkg.satisfies(target["contract"], spec):
                        reason = f"原依赖 module:{name} {spec} 不接受契约 {target['contract']}"
                        break
        else:
            reason = ", ".join(f"{p['kind']}:{p['name']} {p['dependencies'][key[1]]}"
                               for p in lock["packages"] if key[1] in p["dependencies"])
        changes[key] = dict(before=old.get(key), after=new.get(key), reason=reason)
    joint = tuple(k for k in changes if k in old and k in requirements and k not in upgrade)
    return Plan(lock, changes, joint)


def _conflict(bounds):
    # 区间交集由最大下界和最小上界决定，根的通配需求不参与。
    lower = max(bounds, key=lambda item: pkg.interval(item[1])[0])
    upper = min(bounds, key=lambda item: pkg.interval(item[1])[1])
    reasons = dict.fromkeys(_reason(*item) for item in (upper, lower))
    disjoint = pkg.interval(lower[1])[0] >= pkg.interval(upper[1])[1]
    return PackageResolveError(" / ".join(reasons)), disjoint


def _reason(path, spec):
    return " -> ".join(":".join(k) for k in path) + " " + (spec or "*")


def _context(source, snapshot, platform):
    for value in (source, snapshot, platform):
        if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/@:+-]*", value)
                or ".." in value.split("/") or re.match(r"^[A-Za-z]:/", value)
                or value.startswith("file:")):
            raise ValueError(f"invalid portable identifier: {value}")
    return dict(source=source, snapshot=snapshot, platform=platform)


def _check_lock(lock):
    pkg.require_schema("lock", lock)
    if set(lock) != {"schema", "source", "snapshot", "platform", "roots", "packages"}:
        raise ValueError("invalid lock fields")
    _context(lock["source"], lock["snapshot"], lock["platform"])
    selected = {}
    cli_digests = {}
    for row in lock["packages"]:
        fields = {"kind", "name", "version", "contract", "dependencies",
                  "manifest_sha256", "artifact_sha256", "cli"}
        if row["kind"] == "skill" and ("skill_md_sha256" in row or row["cli"]):
            fields.add("skill_md_sha256")
            if not re.fullmatch("[0-9a-f]{64}", row["skill_md_sha256"]):
                raise ValueError("invalid SKILL.md digest")
        if set(row) != fields:
            raise ValueError("invalid package fields")
        key = _key(row)
        if key in selected:
            raise ValueError(f"duplicate package: {key}")
        for name, binding in row["cli"].items():
            pkg.identity("skill", name)
            if (key[0] != "skill" or set(binding) != {"version", "constraint", "artifact_sha256"}
                    or not pkg.satisfies(binding["version"], binding["constraint"])
                    or not re.fullmatch("[0-9a-f]{64}", binding["artifact_sha256"])):
                raise ValueError("invalid CLI binding")
            identity = name, binding["version"]
            digest = binding["artifact_sha256"]
            if cli_digests.setdefault(identity, digest) != digest:
                raise ValueError(f"inconsistent CLI digest: {name} {binding['version']}")
        selected[key] = row
        pkg.release(row["version"])
        pkg.contract(row["contract"])
        for field in ("manifest_sha256", "artifact_sha256"):
            if not re.fullmatch("[0-9a-f]{64}", row[field]):
                raise ValueError(f"invalid {field}")
    roots = {}
    for row in lock["roots"]:
        key = _key(row)
        if key in roots or set(row) != {"kind", "name", "constraint"}:
            raise ValueError("invalid root")
        roots[key] = row["constraint"]
        if key not in selected or (roots[key] is not None and
                                   not pkg.satisfies(selected[key]["contract"], roots[key])):
            raise ValueError(f"invalid root constraint: {key}")
    for row in selected.values():
        for name, spec in row["dependencies"].items():
            target = selected.get(pkg.identity("module", name))
            if not target or not pkg.satisfies(target["contract"], spec):
                raise ValueError(f"invalid edge: {name}")
    if not roots or _order(roots, selected) != lock["packages"]:
        raise ValueError("incomplete or unreachable closure")
    return roots


def _validate(lock):
    try:
        return _check_lock(lock)
    except (TypeError, KeyError, AttributeError, PackageResolveError) as exc:
        raise ValueError("invalid exact lock") from exc


def dump_lock(lock):
    """输出可直接保存为 manifest.lock 的规范 JSON 字节。"""
    _validate(lock)
    return (json.dumps(lock, sort_keys=True, separators=(",", ":")) + "\n").encode()


def replay(raw, candidates, *, source, snapshot, platform, roots=None, lock_sha256=None, cli=()):
    """以外部可信上下文核验锁及缓存。正式索引可指定原始锁摘要。
    candidates 可传候选列表或 fetch(kind, name, version, artifact_sha256) -> Candidate。
    回调须绑定指定源和快照。失败直接中止，不重新求解。"""
    context = _context(source, snapshot, platform)
    if isinstance(raw, str):
        raw = raw.encode()
    if lock_sha256 is not None and _digest(raw) != lock_sha256:
        raise ValueError("lock digest mismatch")
    lock = pkg.parse_manifest(raw)
    required = _validate(lock)
    if roots is not None and required != roots:
        raise ValueError("root selection mismatch")
    if any(lock[k] != v for k, v in context.items()):
        raise ValueError("lock context mismatch")
    pool = None if callable(candidates) else _catalog(candidates, context)
    tools = _tools(cli, context)
    for row in lock["packages"]:
        if pool is None:
            item = candidates(*_key(row), row["version"], row["artifact_sha256"])
            if not isinstance(item, Candidate):
                raise ValueError(f"missing release: {_key(row)}")
            _, actual = _record(item, context)
        else:
            actual = pool.get(_key(row), {}).get(row["version"])
        if actual is None or _bind(actual, tools, exact=row["cli"]) != row:
            raise ValueError(f"missing or changed release: {_key(row)}")
    return lock


def _cli_requirements(key, raw):
    if raw is None:
        return {}
    lines = raw.decode().splitlines()
    if key[0] != "skill" or not lines or lines[0] != "---":
        raise ValueError("invalid SKILL.md")
    meta = pkg.parse_manifest("\n".join(lines[1:lines.index("---", 1)]))
    if not isinstance(meta, dict) or meta.get("name", key[1]) != key[1]:
        raise ValueError("skill identity mismatch")
    specs = meta.get("cli", {})
    if not isinstance(specs, dict):
        raise ValueError("invalid cli mapping")
    for name, spec in specs.items():
        pkg.identity("skill", name)
        pkg.interval(spec)
    return specs


def _tools(cli, context):
    tools = {}
    for tool in cli:
        if any(getattr(tool, k) != v for k, v in context.items()):
            raise ValueError("CLI source, snapshot or platform mismatch")
        pkg.identity("skill", tool.name)
        pkg.contract(tool.version)
        versions = tools.setdefault(tool.name, {})
        if tool.version in versions:
            raise ValueError("duplicate CLI")
        versions[tool.version] = _digest(tool.artifact)
    return tools


def _bind(row, tools, reusable=(), *, preferred=None, exact=None):
    bindings = {}
    if exact is not None and exact.keys() != row["cli"].keys():
        raise ValueError("CLI selection mismatch")
    for name, spec in sorted(row["cli"].items()):
        versions = tools.get(name, {})
        if exact is not None:
            version = exact[name]["version"]
            if version not in versions or not pkg.satisfies(version, spec):
                raise ValueError(f"missing exact CLI: {name} {version}")
        else:
            prior = (preferred or {}).get((_key(row), name))
            version = max((v for v in versions if pkg.satisfies(v, spec)),
                          key=lambda v: (v == prior, (name, v) in reusable, pkg.contract(v)),
                          default=None)
            if version is None:
                raise PackageResolveError(f"skill:{row['name']} -> cli:{name} {spec}")
        bindings[name] = dict(constraint=spec, version=version, artifact_sha256=versions[version])
    return dict(row, cli=bindings)
