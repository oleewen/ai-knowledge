"""Schema 2 managed environment. Pass an existing home and the full desired Plan.

Source.unpack is the trusted package adapter: decode only the verified candidate,
returning relative runtime names mapped to bytes or transaction.File (for modes).
A zero-argument source factory can reload mutable inputs and evidence on approval.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Callable

from modules.core.development import packaging
from modules.core.foundation.common.filesystem import transaction as tx
from ..resolution import v2

LOCK = ".agents/manifest.lock"
STATE = ".agents/.agent-install/environment.json"
CONFIG = ".agents/configs"
ROUTING = ".agents/skills/routing.md"
LEGACY = (".agents/.agent-install/ownership.json", ".agents/platform-discovery.json")
LEGACY_LAYOUTS = (
    ".agents/rules", ".agents/layouts", ".agents/semantics", ".agents/protocols",
    ".agents/scripts", ".agents/.agent-install/manifests",
    ".agents/skills/agent-repair", ".agents/modules/platform/distribution/catalog",
    ".agents/modules/platform/distribution/upgrade", ".agents/modules/platform/distribution/bootstrap",
    ".agents/modules/platform/distribution/src",
)
recover = tx.recover


@dataclass(frozen=True)
class Source:
    plan: v2.Plan
    candidates: list[v2.Candidate]
    unpack: Callable
    ides: tuple[str, ...] | None = None
    config: bytes | None = None
    evidence: str = ""
    cli: tuple[v2.CliCandidate, ...] = ()
    unpack_cli: Callable | None = None
    initialize_config: bool = False
    routing: bytes | None = None


@dataclass(frozen=True)
class Remove:
    roots: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Preview:
    digest: str
    changes: dict
    protected: dict
    baseline: dict
    environment: dict | None
    retire: tuple[str, ...] = ()
    conflicts: frozenset[str] = frozenset()
    residuals: dict = field(default_factory=dict)


def _json(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha(data):
    return sha256(data).hexdigest()


def _key(row):
    return row["kind"], row["name"]


def _prefix(row):
    return f".agents/{row['kind']}s/{row['name']}/"


def _links(lock, ides):
    links = {}
    for ide in ides:
        packaging.identity("skill", ide)
        if ide == "agents":
            raise ValueError("IDE and store overlap")
        for row in lock["packages"]:
            if row["kind"] == "module":
                links[f".{ide}/modules"] = "../.agents/modules"
            else:
                name = row["name"]
                links[f".{ide}/skills/{name}"] = f"../../.agents/skills/{name}"
    return links


def _tools(lock):
    return {f".agents/cli/{name}/{binding['version']}/.venv/": (name, binding["version"])
            for row in lock["packages"] for name, binding in row["cli"].items()}


def _consumers(lock, name, version):
    return {_key(row) for row in lock["packages"]
            if row["cli"].get(name, {}).get("version") == version}


def _validate(state, raw):
    packaging.require_schema("environment", state)
    if (set(state) != {"schema", "lock", "lock_sha256", "files", "ides", "links"}
            or not isinstance(state["ides"], list) or not isinstance(state["files"], dict)):
        raise ValueError("无效的环境记录")
    lock = state["lock"]
    if v2.dump_lock(lock) != raw or state["lock_sha256"] != _sha(raw):
        raise ValueError("环境与精确锁冲突")
    if state["links"] != _links(lock, state["ides"]):
        raise ValueError("链接归属冲突")
    owners = state["files"]
    if set(owners) != {_prefix(row) for row in lock["packages"]} | set(_tools(lock)):
        raise ValueError("文件归属冲突")
    package_dirs = {Path(_prefix(row)) for row in lock["packages"]}
    for directory in package_dirs:
        if package_dirs.intersection(directory.parents):
            raise ValueError(f"父子包安装目录重叠: {directory}")
    seen = set()
    for prefix, files in owners.items():
        if not isinstance(files, dict) or not files:
            raise ValueError("空资源")
        for name, info in files.items():
            rel = Path(name)
            if (not rel.parts or rel.is_absolute() or ".." in rel.parts or str(rel) != name
                    or prefix + name in seen or not isinstance(info, dict)):
                raise ValueError(f"文件归属冲突: {name}")
            if prefix.startswith(".agents/cli/") and set(info) == {"target"}:
                if not isinstance(info["target"], str) or not info["target"]:
                    raise ValueError("无效 CLI 链接")
            elif (set(info) != {"sha256", "mode"} or type(info["mode"]) is not int
                  or not 0 <= info["mode"] <= 0o777
                  or not isinstance(info["sha256"], str)
                  or not re.fullmatch("[0-9a-f]{64}", info["sha256"])):
                raise ValueError(f"无效文件摘要或模式: {name}")
            seen.add(prefix + name)
    for row in lock["packages"]:
        files = owners[_prefix(row)]
        if (files.get("manifest.yaml", {}).get("sha256") != row["manifest_sha256"] or
                files.get("SKILL.md", {}).get("sha256") != row.get("skill_md_sha256")):
            raise ValueError("清单或技能摘要失配")


def read(home):
    """Return the verified environment (including lock), or None for a fresh home."""
    if tx.pending(home):
        raise tx.Conflict("有未完成事务，请先恢复并重新计算计划")
    state = _read(Path(home))
    if tx.pending(home):
        raise tx.Conflict("环境正在变化，请重新计算计划")
    return state


def _read(home):
    for name in LEGACY_LAYOUTS:
        path = tx.checked(home, name)
        if path.is_symlink() or path.exists():
            raise ValueError(f"检测到历史布局 {path}，请人工核对，未自动迁移或删除")
    records = tx.snapshot(home, [LOCK, STATE, *LEGACY])
    if any(records[key] for key in LEGACY):
        raise ValueError("旧记录须先迁移")
    if not records[LOCK] and not records[STATE]:
        return None
    if not all("sha256" in (records[key] or {}) for key in (LOCK, STATE)):
        raise ValueError("安装记录缺失或类型冲突")
    state = packaging.parse_manifest((home / STATE).read_bytes())
    _validate(state, (home / LOCK).read_bytes())
    return state


def _resources(source, previous):
    lock = source.plan.lock
    raw = v2.dump_lock(lock)
    pool = list(source.candidates)
    v2.replay(raw, pool, cli=source.cli, **{k: lock[k] for k in ("source", "snapshot", "platform")})
    artifacts = {(_sha(item.artifact), _sha(item.manifest)): item for item in pool}
    owners, payload = {}, {}
    for row in lock["packages"]:
        item = artifacts[row["artifact_sha256"], row["manifest_sha256"]]
        manifest = packaging.parse_manifest(item.manifest)
        include = [Path(p) for p in manifest["distribution"]["include"]]
        prefix = _prefix(row)
        files = owners[prefix] = {}
        for name, value in source.unpack(item).items():
            if name != "manifest.yaml" and not any(Path(name).is_relative_to(p) for p in include):
                raise ValueError(f"未发布资源: {name}")
            file = tx.File(value) if isinstance(value, bytes) else value
            files[name] = dict(sha256=_sha(file.data), mode=file.mode)
            payload[prefix + name] = file
        for path in include:
            if not any(Path(name).is_relative_to(path) for name in files):
                raise ValueError(f"缺少运行资源: {path}")
    tools = {(item.name, item.version): item for item in source.cli}
    for prefix, key in _tools(lock).items():
        if source.unpack_cli is None:
            raise ValueError("缺少 CLI 运行文件适配器")
        files = owners[prefix] = {}
        for name, value in source.unpack_cli(tools[key]).items():
            file = tx.File(value) if isinstance(value, bytes) else value
            if isinstance(file, tx.Link):
                files[name] = dict(target=file.target)
            else:
                files[name] = dict(sha256=_sha(file.data), mode=file.mode)
            payload[prefix + name] = file
    ides = previous.get("ides", []) if source.ides is None else sorted(set(source.ides))
    state = dict(schema=2, lock=lock, lock_sha256=_sha(raw), files=owners,
                 ides=ides, links=_links(lock, ides))
    _validate(state, raw)
    return state, payload


def _owned(state):
    files = {prefix + name: info for prefix, group in state.get("files", {}).items()
             for name, info in group.items()}
    files.update({name: dict(target=target) for name, target in state.get("links", {}).items()})
    return files


def _matches(actual, expected):
    return actual and all(actual.get(k) == v for k, v in expected.items())


class _InvalidRemoval(ValueError):
    pass


def _remaining(previous, request):
    lock = previous.get("lock", {})
    removed = set(request.roots)
    roots = lock.get("roots", [])
    if not removed or not removed <= {_key(row) for row in roots}:
        raise _InvalidRemoval("只能移除显式根")
    keep = [row for row in roots if _key(row) not in removed]
    if not keep:
        return {}
    packages = {_key(row): row for row in lock["packages"]}
    active = {}

    def visit(key):
        if key in active:
            return
        row = packages[key]
        for name in sorted(row["dependencies"]):
            visit(("module", name))
        active[key] = row

    for root in sorted(map(_key, keep)):
        visit(root)
    lock = dict(lock, roots=keep, packages=list(active.values()))
    raw = v2.dump_lock(lock)
    files = {_prefix(row): previous["files"][_prefix(row)] for row in active.values()}
    files.update({prefix: previous["files"][prefix] for prefix in _tools(lock)})
    return dict(previous, lock=lock, lock_sha256=_sha(raw), files=files,
                links=_links(lock, previous["ides"]))


def _cli_unknown(home, prefix, names):
    version = tx.checked(home, str(Path(prefix).parent))
    if version.is_symlink():
        raise tx.Conflict(str(version))
    known = {home / name for name in names if name.startswith(prefix)}
    dirs = {parent for path in known for parent in path.parents}
    for path in version.rglob("*"):
        if path not in known and (path not in dirs or path.is_symlink() or not path.is_dir()):
            yield str(path.relative_to(home))


def _unknown(home, previous, owned):
    for prefix in previous.get("files", {}):
        if prefix.startswith(".agents/cli/"):
            yield from _cli_unknown(home, prefix, owned)
            continue
        root = tx.checked(home, prefix.rstrip("/"))
        if root.is_symlink():
            raise tx.Conflict(str(root))
        for path in root.rglob("*"):
            name = str(path.relative_to(home))
            if name not in owned and (path.is_symlink() or path.is_file()):
                yield name


def preview(home, request):
    home = Path(home)
    previous = read(home) or {}
    source = request() if callable(request) else request
    offline = isinstance(source, Remove)
    if offline:
        state, payload = _remaining(previous, source), {}
    else:
        state, payload = _resources(source, previous)
        roots = {_key(row) for row in previous.get("lock", {}).get("roots", [])}
        if not roots <= set(map(_key, state["lock"]["roots"])):
            raise ValueError("计划丢失既有根，请显式卸载")
    for prefix in _tools(state.get("lock", {"packages": []})):
        if prefix not in previous.get("files", {}):
            version = tx.checked(home, str(Path(prefix).parent))
            if version.exists() or version.is_symlink():
                raise tx.Conflict(f"未受管 CLI 目录: {version}")
    old, new = _owned(previous), _owned(state)
    baseline = tx.snapshot(home, [*sorted(old.keys() | new.keys()), CONFIG, LOCK, STATE, *LEGACY])
    routing = None if offline else source.routing
    if routing is not None:
        baseline.update(tx.snapshot(home, [ROUTING]))
    changes = {}
    protected = {name: "未受管" for name in _unknown(home, previous, old)}
    for name in sorted(old.keys() | new.keys()):
        current = baseline[name]
        if current and (name not in old or not _matches(current, old[name])):
            protected[name] = "手改或未受管"
            continue
        if name not in new:
            if current:
                changes[name] = None
        elif not offline and not _matches(current, new[name]):
            changes[name] = (tx.Link(new[name]["target"]) if "target" in new[name]
                             else payload[name])
    # A virtual environment is one unit. Partial deletion can break a local edit.
    conflicts = protected.keys() & new.keys()
    retire = []
    for prefix, key in _tools(previous.get("lock", {"packages": []})).items():
        if prefix in state.get("files", {}):
            if (state["files"][prefix] == previous["files"][prefix]
                    and _consumers(state["lock"], *key) < _consumers(previous["lock"], *key)
                    and not any(name.startswith(prefix) for name in changes)):
                for name in protected:
                    if name.startswith(prefix):
                        conflicts.discard(name)
            continue
        if any(p.startswith(str(Path(prefix).parent) + "/") for p in protected):
            for name in list(changes):
                if name.startswith(prefix):
                    protected[name] = "同版 CLI 含本地修改或未知文件"
                    del changes[name]
        else:
            retire.append(prefix)
            for name in previous["files"][prefix]:
                changes.pop(prefix + name, None)
    # Shared defaults are user-editable and outside package ownership.
    if routing is not None:
        if baseline[ROUTING] is None:
            changes[ROUTING] = tx.File(routing)
        elif "target" in baseline[ROUTING]:
            raise ValueError("路由路径为软链")
    config = None if offline else source.config
    if not offline and (source.initialize_config or config is not None):
        if baseline[CONFIG] and "target" in baseline[CONFIG]:
            raise ValueError("配置路径为软链")
        if config is None and baseline[CONFIG] is None:
            config = b"WORK_SPACE=~\n"
        if config is not None and not _matches(baseline[CONFIG], {"sha256": _sha(config)}):
            changes[CONFIG] = tx.File(config, 0o600)
    records = [(LOCK, v2.dump_lock(state["lock"])), (STATE, _json(state))] if state else []
    if not state:
        changes.update({LOCK: None, STATE: None})
    for name, data in records:
        if not _matches(baseline[name], {"sha256": _sha(data)}):
            changes[name] = tx.File(data, 0o600)
    approval = dict(retire=sorted(retire), conflicts=sorted(conflicts), home=str(home.resolve()), baseline=baseline, state=state,
                    protected=protected, evidence=None if offline else source.evidence,
                    routing=_sha(routing) if routing is not None else None,
                    config=_sha(config) if config is not None else None,
                    joint=None if offline else source.plan.joint,
                    reasons=None if offline else sorted(source.plan.changes.items()))
    return Preview(_sha(_json(approval)), changes, protected, baseline, state or None,
                   tuple(retire), frozenset(conflicts))


def apply(home, request, approved, *, checkpoint=None):
    def confirmed():
        try:
            result = preview(home, request)
        except _InvalidRemoval as error:
            raise tx.Conflict("显式根已变化，请重新计算计划") from error
        if result.digest != approved:
            raise tx.Conflict("计划已变化，请重新计算计划")
        if result.conflicts and not isinstance(request, Remove):
            raise tx.Conflict(f"拒绝覆盖: {result.protected}")
        return result

    with tx.exclusive(home):
        plan = confirmed()

    def verify():
        if _read(Path(home)) != plan.environment:
            raise tx.Conflict("写后记录失配")

    tx.commit(home, plan.changes, plan.baseline, validate=confirmed,
              verify=verify, checkpoint=checkpoint)
    for prefix in plan.retire:
        try:
            _retire(Path(home), prefix, plan)
        except (OSError, ValueError, tx.Conflict) as error:
            plan.residuals[prefix] = str(error)
    return plan


def _retire(home, prefix, plan):
    """Separate batch: a cleanup failure cannot undo successful activation."""
    baseline = {k: v for k, v in plan.baseline.items() if k.startswith(prefix)}
    with tx.exclusive(home):
        if tx.pending(home):
            raise tx.Conflict("有未完成事务")
        if _read(home) != plan.environment:
            raise tx.Conflict("绑定已变化")
        version = tx.checked(home, str(Path(prefix).parent))
        if not version.exists() and not version.is_symlink():
            return
        if tx.snapshot(home, baseline) != baseline:
            raise tx.Conflict("旧版 CLI 已变化")

        # Keep cleanup out of the activation journal. Never recursively discard
        # the quarantine: an editor may still hold a handle to the moved tree.
        root = Path(tempfile.mkdtemp(dir=version.parent, prefix=".retire-"))
        moved = root / version.name
        local = f"{version.name}/.venv/"
        expected = {local + k.removeprefix(prefix): v for k, v in baseline.items()}
        try:
            version.replace(moved)
            unknown = next(_cli_unknown(root, local, expected), None)
            if unknown or tx.snapshot(root, expected) != expected:
                raise tx.Conflict(f"旧版 CLI 已变化: {unknown or version}")
            if version.exists() or version.is_symlink():
                raise tx.Conflict(f"旧版路径已重新占用: {version}")
            for name, stamp in expected.items():
                if stamp:
                    if tx.snapshot(root, [name])[name] != stamp:
                        raise tx.Conflict(f"隔离后文件已变化: {name}")
                    tx.checked(root, name).unlink()
            dirs = {parent for name in expected for parent in (root / name).parents
                    if parent.is_relative_to(moved)}
            for directory in sorted(dirs, key=lambda p: -len(p.parts)):
                try:
                    directory.rmdir()
                except FileNotFoundError:
                    pass
        except (OSError, ValueError, tx.Conflict) as error:
            if moved.exists() or moved.is_symlink():
                if version.exists() or version.is_symlink():
                    raise tx.Conflict(f"{error}，隔离残留: {moved}") from error
                try:
                    moved.rename(version)
                except OSError as conflict:
                    raise tx.Conflict(f"{error}，隔离残留: {moved} ({conflict})") from conflict
            root.rmdir()
            raise
        root.rmdir()
        if version.exists() or version.is_symlink():
            raise tx.Conflict(f"旧版路径已重新占用: {version}")


def python_cli(item: v2.CliCandidate):
    """Source.unpack_cli adapter for a self-contained Python script or zipapp.

    Build a minimal POSIX venv without executing the artifact during preview.
    Resolve the interpreter relative to the launcher even in homes with spaces.
    """
    python = Path(sys.executable).resolve()
    return {
        "pyvenv.cfg": f"home = {python.parent}\ninclude-system-site-packages = false\n".encode(),
        "bin/python": tx.Link(str(python)),
        "app.pyz": item.artifact,
        f"bin/{item.name}": tx.File(
            b'#!/bin/sh\nexec "${0%/*}/python" -IB "${0%/*}/../app.pyz" "$@"\n', 0o755),
    }


def cli_path(home, skill, name):
    """Resolve only the exact local binding, independently of IDE and PATH."""
    state = read(home) or {}
    for row in state.get("lock", {}).get("packages", []):
        if _key(row) == ("skill", skill) and name in row["cli"]:
            version = row["cli"][name]["version"]
            prefix = f".agents/cli/{name}/{version}/.venv/"
            entry = f"bin/{name}"
            if entry in state["files"][prefix]:
                return tx.checked(Path(home), prefix + entry)
    raise ValueError(f"缺少 CLI 入口: {skill} -> {name}")
