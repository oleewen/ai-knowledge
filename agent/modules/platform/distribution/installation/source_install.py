"""Read-only source planning for agent-install. No shell or package hooks."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from typing import Callable

from modules.core.development import packaging
from modules.core.foundation.common.filesystem import read_snapshot, transaction as tx
from ..resolution import v2
from . import artifacts, managed


def _collect(root, paths):
    files = {}
    for name in paths:
        path = root / name
        for child in [path, *path.rglob("*")]:
            if child.is_symlink() or child.resolve() != child:
                raise ValueError(f"拒绝链接: {child}")
            if child.is_dir():
                continue
            if not child.is_file() or child.stat().st_nlink != 1:
                raise ValueError(f"非法文件或硬链接: {child}")
            relative = child.relative_to(root).as_posix()
            _, raw = read_snapshot(root, relative)
            files[relative] = (raw, bool(child.stat().st_mode & 0o111))
    return files


PUBLIC_MODULES = ("core/engineering/contracts", "core/writing", "core/foundation/scripts/lib")
EXPLICIT = frozenset({"agent-publish", "kb-publish"})


def _source(agent, names):
    if not names:
        defaults = sorted(path.name for path in (agent / "skills").iterdir()
                          if path.name not in EXPLICIT | {"agent-repair"}
                          and ((path / "manifest.yaml").is_file() or (path / "SKILL.md").is_file()))
        names = (*defaults, *PUBLIC_MODULES)
    roots = {}
    for name in names:
        packaging.identity("module", name)
        for kind in ("skill", "module"):
            v2.require_active((kind, name))
        options = [(kind, name) for kind in ("skill", "module")
                   if (agent / (kind + "s") / name / "manifest.yaml").is_file()]
        if len(options) != 1:
            raise ValueError(f"包名缺失或歧义: {name}")
        roots[options[0]] = None
    pool = {}
    pending = list(roots)
    while pending:
        key = kind, name = pending.pop()
        if key in pool:
            continue
        root = agent / (kind + "s") / name
        if root.resolve() != root:
            raise ValueError("源码路径含链接")
        manifest = packaging.load_v2(root)
        if packaging.validate_v2(manifest) != key:
            raise ValueError(f"源码身份不符: {key}")
        files = _collect(root, ["manifest.yaml", *manifest["distribution"]["include"]])
        pool[key] = artifacts.encode(files)
        pending.extend(("module", dep) for dep in manifest.get("dependencies", {}))
    return roots, pool


def _key(row):
    return row["kind"], row["name"]


def _retain(home, previous, roots, pool):
    # Only reconstruct untouched packages reachable from retained roots.
    rows = {_key(row): row for row in previous["lock"]["packages"]}
    pending = []
    for row in previous["lock"]["roots"]:
        key = _key(row)
        if key not in roots:
            roots[key] = row["constraint"]
            pending.append(key)
    while pending:
        key = kind, name = pending.pop()
        if key in pool:
            continue
        prefix = f".agents/{kind}s/{name}/"
        files = _collect(home / prefix, previous["files"][prefix])
        raw = artifacts.encode(files)
        if sha256(raw).hexdigest() != rows[key]["artifact_sha256"]:
            raise ValueError(f"未选包内容变化: {name}")
        pool[key] = raw
        pending.extend(("module", dep) for dep in rows[key]["dependencies"])


def _tools(home, previous, provider, context):
    tools = list(provider(**context)) if provider else []
    installed = set()
    for row in previous.get("lock", {}).get("packages", []):
        for name, binding in row["cli"].items():
            version = binding["version"]
            key = name, version
            if key in installed:
                continue
            expected = binding["artifact_sha256"]
            matches = [t for t in tools if (t.name, t.version) == key]
            if not matches:
                path = tx.checked(home, f".agents/cli/{name}/{version}/.venv/app.pyz")
                if not path.is_file() or path.is_symlink():
                    continue
                _, raw = read_snapshot(home, path.relative_to(home))
                matches = [v2.CliCandidate(**context, name=name, version=version, artifact=raw)]
                tools.extend(matches)
            if any(sha256(item.artifact).hexdigest() != expected for item in matches):
                raise ValueError(f"CLI 制品变化: {name} {version}")
            installed.add(key)
    return tuple(tools), installed


def _versions(previous, lock):
    old = {_key(row): row for row in previous.get("lock", {}).get("packages", [])}
    new = {_key(row): row for row in lock["packages"]}
    versions = {}
    downgrades = []
    for key in sorted(old.keys() | new.keys()):
        before = old.get(key, {}).get("version")
        after = new.get(key, {}).get("version")
        name = ":".join(key)
        versions[name] = dict(before=before, after=after, changed=old.get(key) != new.get(key),
                              consumers=[p["name"] for p in new.values()
                                         if key[0] == "module" and key[1] in p["dependencies"]])
        if before and after and packaging.release(after) < packaging.release(before):
            downgrades.append(name)
        old_cli = old.get(key, {}).get("cli", {})
        new_cli = new.get(key, {}).get("cli", {})
        for tool in sorted(old_cli.keys() | new_cli.keys()):
            binding = f"cli:{key[1]}:{tool}"
            prior = old_cli.get(tool, {}).get("version")
            target = new_cli.get(tool, {}).get("version")
            versions[binding] = dict(before=prior, after=target, consumers=[key[1]],
                                     changed=old_cli.get(tool) != new_cli.get(tool))
            if prior and target and packaging.contract(target) < packaging.contract(prior):
                downgrades.append(binding)
    return versions, downgrades


AGENT = Path(__file__).resolve().parents[4]


def _checked_external(path):
    base = path.resolve(strict=True)
    if (path.is_symlink() or base.is_relative_to(AGENT) or not base.is_dir()
            or (base / ".git").exists() or (base / "install.yaml").exists()
            or (base / "agent/skills").is_dir()
            or any((p / "agent/skills").is_dir() and base.is_relative_to(p / "agent")
                   for p in base.parents)):
        raise ValueError("禁止仓库、分类或 CLI 来源")
    return base


def _external(path):
    base = _checked_external(path)
    roots = [base] if (base / "SKILL.md").is_file() else sorted(
        p for p in base.iterdir() if (p / "SKILL.md").is_file())
    pool = {}
    review = {}
    for root in roots:
        if root != base:
            _checked_external(root)
        files = _collect(root, ["."])
        lines = files["SKILL.md"][0].decode().splitlines()
        meta = packaging.parse_manifest("\n".join(lines[1:lines.index("---", 1)]))
        name = meta["name"]
        key = packaging.identity("skill", name)
        if key in pool or (AGENT / "skills" / name / "SKILL.md").exists():
            raise ValueError(f"重复或本仓技能: {name}")
        for filename, (raw, executable) in files.items():
            review[str(root / filename)] = _review(raw, executable)
        if "manifest.yaml" in files:
            manifest = packaging.load_v2(root)
            if packaging.validate_v2(manifest) != key:
                raise ValueError("外部身份冲突")
            files = {k: v for k, v in files.items() if k == "manifest.yaml" or any(
                Path(k).is_relative_to(p) for p in manifest["distribution"]["include"])}
        else:
            # A bare external skill has no official release. Keep its placeholder
            # local to this source, with the real revision identified by digest.
            manifest = dict(schema=2, kind="skill", name=name, version="1970.0101.1",
                            contract="0.0.0", exports={"entry": "SKILL.md"},
                            distribution={"include": sorted(files)})
            files["manifest.yaml"] = (json.dumps(manifest).encode(), False)
        pool[key] = artifacts.encode(files)
    if not pool:
        raise ValueError("未发现外部技能")
    return dict.fromkeys(pool), pool, review


def _review(raw, executable):
    hints = []
    if any(word in raw.lower() for word in (b"http", b"curl", b"wget", b"socket")):
        hints.append("网络访问")
    if any(word in raw for word in (b"open(", b"rm ", b"touch ", b">", b"Path(")):
        hints.append("文件访问")
    return dict(sha256=sha256(raw).hexdigest(), executable=executable, hints=hints)


@dataclass(frozen=True)
class Install:
    home: Path
    meta: Path | None = None
    packages: tuple = ()
    external: Path | None = None
    cli: Callable | None = None

    def source(self):
        review = {}
        routing = None
        if self.external:
            if self.meta or self.packages:
                raise ValueError("外部来源须单独选择")
            agent = self.external.resolve()
            origin = "external/" + sha256(str(agent).encode()).hexdigest()
            roots, pool, review = _external(self.external)
        else:
            agent = self.meta.resolve() / "agent" if self.meta else AGENT
            origin = "local-source"
            roots, pool = _source(agent, self.packages)
            # The shared routing document mirrors its store location, outside skill packages.
            route = Path(managed.ROUTING).relative_to(".agents").as_posix()
            if not self.packages and (agent / route).is_file():
                _, routing = read_snapshot(agent, route)
        previous = managed.read(self.home)
        if previous:
            if previous["lock"]["source"] != origin or previous["lock"]["platform"] != sys.platform:
                raise ValueError("来源或平台冲突")
            _retain(self.home, previous, roots, pool)
        snapshot = sha256(b"".join(sha256(pool[k]).digest() for k in sorted(pool))).hexdigest()
        context = dict(source=origin, platform=sys.platform, snapshot=snapshot)
        candidates = [artifacts.candidate(raw, **context) for raw in pool.values()]
        tools, installed = _tools(self.home, previous or {}, self.cli, context)
        plan = v2.solve(roots, candidates, cli=tools, installed_cli=installed, **context)
        if self.external:
            for tool in tools:
                review[f"cli:{tool.name}@{tool.version}"] = _review(tool.artifact, True)
        evidence = json.dumps(dict(path=str(agent), review=review), sort_keys=True)
        return managed.Source(plan, candidates, artifacts.unpack, evidence=evidence,
                              ides=None if previous else ("codex",), cli=tools,
                              unpack_cli=managed.python_cli, routing=routing,
                              initialize_config=not self.external and any(kind == "skill" for kind, _ in roots))

    def preview(self):
        source = self.source()
        plan = managed.preview(self.home, source)
        versions, downgrades = _versions(managed.read(self.home) or {}, source.plan.lock)
        audit = json.loads(source.evidence)
        actions = {}
        for name, value in plan.changes.items():
            if value is None:
                actions[name] = "remove"
            elif isinstance(value, tx.Link):
                actions[name] = "link"
            else:
                actions[name] = "replace" if plan.baseline[name] else "create"
        return dict(versions=versions, downgrades=downgrades, approval=plan.digest,
                    target=str(self.home.resolve()), source=audit["path"], review=audit["review"],
                    lock=source.plan.lock, changes=sorted(plan.changes), protected=plan.protected,
                    actions=actions, retire=plan.retire, conflicts=sorted(plan.conflicts),
                    owners=plan.environment["files"], links=plan.environment["links"],
                    regression=None if self.external else "Full / Integration 未核实")

    def check_target(self, activate_home, *, writing):
        current = self.home.samefile(Path.home())
        account = current
        if os.name == "posix":
            import pwd
            account = self.home.samefile(pwd.getpwuid(os.getuid()).pw_dir)
        if activate_home:
            if self.external or not (current and account):
                raise ValueError("激活仅支持当前账户的真实主目录与仓库源码")
            if any(os.getenv(key) for key in ("AGENT_REGRESSION_ACTIVE", "TEST_ROUND_ID",
                                             "PYTEST_CURRENT_TEST", "TEST_CASE_DIR", "CI")):
                raise ValueError("测试或回归环境禁止激活真实主目录")
        elif writing and (current or account):
            raise ValueError("默认仅限隔离目标，真实主目录须显式预览并批准激活")

    def apply(self, approval, *, gate=None, downgrade=False, reviewed=False, activate_home=False):
        """The source adapter verifies a single Full + Integration round."""
        self.check_target(activate_home, writing=True)
        plan = self.preview()
        if plan["approval"] != approval:
            raise ValueError("计划已变化，须重新审核")
        if plan["downgrades"] and not downgrade:
            raise ValueError("须明确确认降级")
        if self.external and not reviewed:
            raise ValueError("外部技能须明确审核授权")
        repo = self.meta or AGENT.parent
        evidence = gate(repo) if gate and not self.external else None
        if not self.external and not evidence:
            raise ValueError("回归未通过")

        if activate_home and (not isinstance(evidence, dict) or evidence.get("ready") is not True
                              or not all(evidence.get(k) for k in ("round_id", "baseline", "full", "integration"))):
            raise ValueError("真实主目录须有完整双套回归证据")

        def reload():
            self.check_target(activate_home, writing=True)
            if not self.external and gate(repo) != evidence:
                raise ValueError("回归证据已变化")
            source = self.source()
            if not downgrade and _versions(managed.read(self.home) or {}, source.plan.lock)[1]:
                raise ValueError("须明确确认降级")
            return source

        current = managed.preview(self.home, reload)
        if not current.conflicts:
            return managed.apply(self.home, reload, approval)

        # The managed API rejects all conflicts. Only an identical combination
        # can restore absent resources without changing either ownership record.
        def validate():
            check = managed.preview(self.home, reload)
            if (check.digest != approval or check.environment != managed.read(self.home)
                    or any(check.baseline[name] is not None or value is None
                           for name, value in check.changes.items())):
                raise ValueError("本地改动冲突，仅可补齐原组合缺件")

        if current.digest != approval:
            raise ValueError("计划已变化")
        tx.commit(self.home, current.changes, current.baseline, validate=validate)
        return current
