"""一次性转换 01 盘点的旧清单。仅对隔离的 agent 副本调用 convert(root)。"""
import ast
import os
from pathlib import Path

import yaml

from modules.core.development import packaging as pkg
from modules.core.foundation.common import filesystem


_FS = "core/foundation/common/filesystem"
_FIRST = "2026.12.19.1"
_SNAPSHOT = "2026.12.19.2"
# c548dc7f 仅这两个身份未声明契约。以盘点通过的公开导出建立首版。
_INITIAL = {("skill", "sdd"), ("module", "knowledge/ontology/model")}


def _baseline(old):
    data = old.copy()
    key = pkg.identity(data.get("kind"), data.get("name"))
    schema = data.pop("schema_version", None)
    if key == ("module", "knowledge/ontology/model") and "schema_version" not in old:
        schema = 1
    if type(schema) is not int or schema != 1 or "schema" in old or "contract" in old:
        raise ValueError(f"unexpected legacy schema: {key}")
    legacy = data.pop("contract_version", "1.0" if key in _INITIAL else None)
    expected = "3.0" if key == ("skill", "grilling") else "1.0"
    if legacy != expected:
        raise ValueError(f"unverified contract: {key} {legacy}")
    day, serial = pkg.version(data["version"])
    data["schema"] = 2
    data["contract"] = "3.0.0" if legacy == "3.0" else "1.0.0"
    if key == ("module", _FS):
        if data["version"] not in (_FIRST, _SNAPSHOT):
            raise ValueError("unverified filesystem release")
        data["contract"] = {_FIRST: "1.0.0", _SNAPSHOT: "1.1.0"}[data["version"]]
    data["version"] = f"{day:%Y.%m%d}.{serial}"
    # Tag 仅消费 Overview 受管区域，保留其余包的治理依赖。
    if key == ("module", "knowledge/authoring/maintenance/tag"):
        data["dependencies"].pop("knowledge/authoring/authoring/governance", None)
    for feature, edges in data.pop("optional_dependencies", {}).items():
        capabilities = data.setdefault("capabilities", {})
        if feature in capabilities:
            raise ValueError(f"duplicate capability: {feature}")
        capabilities[feature] = edges
    return key, data


def _files(path, entries):
    for entry in entries:
        item = path.parent / entry
        for file in sorted(item.rglob("*")) if item.is_dir() else [item]:
            if file != path and file.is_file() and not file.is_symlink():
                yield file


def _snapshot_usage(file, text):
    """按导入绑定匹配真实调用，不将注释、字符串或同名函数计作消费。"""
    tree = ast.parse(text)
    bindings = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                target = f"{node.module}.{alias.name}"
                if target.startswith("modules.core.foundation.common.filesystem"):
                    bindings[alias.asname or alias.name] = target
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bindings[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            head, dot, tail = ast.unparse(node.func).partition(".")
            target = bindings.get(head, "") + dot + tail
            for symbol in ("read_snapshot", "snapshot"):
                if target == "modules.core.foundation.common.filesystem." + symbol:
                    yield dict(kind="call", file=str(file), line=node.lineno, symbol=symbol)


# 只把明确点名依赖的说明作设计依据。未发现消费点的边保留为待核。
_DOC = {
    "common": "依赖 Common", "spring": "Spring 工程", "java": "依赖 Java",
    "model": "Model", "overview": "`overview`", "governance": "`governance`",
    "document": "Instance Document", "contracts": "Contracts",
    "installation": "Installation", "publishing": "Publishing", "resolution": "Resolution",
}


# c548dc7f 的间接导入、规范和语义对应。语义相符不证明运行时需要直接依赖。
_MODEL_RULES = "modules/knowledge/ontology/model/contracts/governance.md"
_AUTHORING = {
    "maintenance/merge": ("governance.require_write(record)", "按事实所有权处理冲突"),
    "maintenance/revise": ("def fact_change_handoff(", "实体更新与章节同步分别报告"),
    "production/archive": ("if not governance_pass:", "实体事实与章节摘要"),
    "production/distill": ('LAYERS = ("application"', "application → system → business → enterprise"),
    "production/extract": ("def map_to_target(", "overview 候选不自动成为已确认事实"),
}
_SHARED = {
    "sdx-decision": "ADR-*.md", "sdx-domain-division": "DOMAIN-MAP.md",
    "sdx-fsd": "FSD-*.md", "sdx-solution": "SOLUTION-*.md", "sdx-test": "TDS-*.md",
}


def _reviewed(root, path, owner, provider):
    def cite(relative, token):
        file = root / relative
        if file.resolve() != file or not file.is_file():
            return None
        for i, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            if token in line:
                return dict(file=str(relative), line=i, text=token)
        return None

    def proof(kind, *refs):
        if not all(refs):
            return None
        status = "间接导入" if kind == "transitive" else "未核实直接运行消费"
        return dict(**refs[0], kind=kind, status=status, basis=list(refs[1:]))

    local = path.parent.relative_to(root)
    if provider in ("sdx/shared", "sdx/decision") and owner.startswith("sdx-"):
        design = cite("DESIGN.md", "Shared 提供身份/路径/追溯，Decision 按阶段查询有效结论")
        # 有些隔离副本仅包含 modules 和 skills，此时仅使用包内公开依据。
        extra = [design] if design else []
    if owner in _SHARED and provider == "sdx/shared":
        refs = [cite(local / "SKILL.md", _SHARED[owner]),
                cite("modules/sdx/README.md", "所有 SDX 技能"),
                cite("modules/sdx/shared/contracts/identity.md", "需求链统一标识"), *extra]
        if owner == "sdx-fsd":
            return proof("transitive", *refs,
                         cite(local / "scripts/fsd.py", "from modules.sdx import architecture"),
                         cite("modules/sdx/architecture/__init__.py", "from .handoff import"),
                         cite("modules/sdx/architecture/handoff.py", "from modules.sdx.shared import ArtifactReference"))
        return proof("design", *refs)
    if owner == "sdx-architecture" and provider == "sdx/decision":
        return proof("design", cite(local / "SKILL.md", "ASD"),
                     cite("modules/sdx/README.md", "各阶段也可按需调用公开契约"),
                     cite("modules/sdx/decision/__init__.py", "def require_accepted("), *extra)
    if owner == "kn-build" and provider == "knowledge/indexing/blocks":
        return proof("transitive", cite(local / "scripts/build.py", "navigation.patch_index_guide("),
                     cite("modules/knowledge/indexing/navigation/__init__.py", "from modules.knowledge.indexing import blocks"),
                     cite("modules/knowledge/indexing/blocks/__init__.py", "def update_block("))
    if owner == "kn-extract" and provider == "knowledge/authoring/authoring/governance":
        return proof("design", cite(local / "scripts/extract.py", "extract.map_to_target("),
                     cite("modules/knowledge/authoring/production/extract/README.md", "可直接交 Governance 核验"),
                     cite("modules/knowledge/authoring/authoring/governance/__init__.py", "def evaluate_gate("))
    if owner == "knowledge/instance/document" and provider == "core/foundation/common/markdown":
        return proof("design", cite(local / "markdown.py", "def parse_frontmatter("),
                     cite(local / "README.md", "复用 foundation markdown"))
    if owner.startswith("knowledge/authoring/") and provider == "knowledge/ontology/model":
        pair = _AUTHORING.get(owner.removeprefix("knowledge/authoring/"))
        if pair:
            return proof("semantic", cite(local / "__init__.py", pair[0]), cite(_MODEL_RULES, pair[1]))
    return None


def _usage(root, path, data, group, name):
    dev = group == "dev_dependencies"
    if group == "dependencies":
        reviewed = _reviewed(root, path, data["name"], name)
        if reviewed:
            return reviewed
    entries = data["distribution"].get("dev" if dev else "include", [])
    dotted = name.replace("/", ".")
    parent, _, leaf = dotted.rpartition(".")
    calls = []
    reference = None
    for file in _files(path, entries):
        text = file.read_text(encoding="utf-8", errors="replace")
        relative = file.relative_to(root)
        if name == _FS and file.suffix == ".py":
            calls.extend(_snapshot_usage(relative, text))
        link = os.path.relpath(root / "modules" / name, file.parent) + "/"
        tokens = [name, dotted, link, f"{parent} import {leaf}", '", "'.join(name.split("/"))]
        if name == "knowledge/indexing/blocks":
            tokens.append("保留实体区块")
        if path.parent.parent == (root / "modules" / name).parent:
            tokens.append(f"from ..{leaf} import")
        if name == "platform/distribution/upgrade":
            tokens.append("distribution import installation, upgrade")
        if name == "knowledge/ontology/model":
            tokens.append("Ontology Model")
        if name == "knowledge/federation":
            tokens.append("经 Federation")
        if name == "sdx/shared":
            tokens.extend(["IDEA-ID", "阶段交接", "交接就绪"])
        if name == "sdx/architecture":
            tokens.append("架构基线")
        if name.endswith("/spring"):
            tokens.append("Spring 集成")
        for i, line in enumerate(text.splitlines(), 1):
            if any(token in line for token in tokens):
                reference = dict(kind="reference", file=str(relative), line=i, text=line.strip()[:240])
                if name != _FS:
                    return reference
    if calls:
        return max(calls, key=lambda usage: usage["symbol"] == "read_snapshot")
    if reference:
        return reference
    readme = path.with_name("README.md")
    if not dev and readme.is_file() and not readme.is_symlink():
        tokens = ["/".join(name.split("/")[-2:]), _DOC.get(leaf, name), f"`{leaf}`"]
        if name.endswith("/java"):
            tokens.append("Java 或 Spring 工程")
        for i, line in enumerate(readme.read_text(encoding="utf-8").splitlines(), 1):
            if name == "knowledge/authoring/authoring/governance" and "不依赖 Governance" in line:
                return dict(kind="conflict", file=str(readme.relative_to(root)), line=i, text=line[:240])
            if any(token in line for token in tokens):
                return dict(kind="design", file=str(readme.relative_to(root)), line=i, text=line[:240])
    # 有些策略包、编排技能只声明组合。显式标记，不能据此声称验证了运行调用。
    return dict(kind="declared", file=str(path.relative_to(root)), group=group, provider=name,
                entries=data["exports"], status="未核实直接消费")


def _bounds(provider, span, source, usage):
    # 01 盘点只有两个旧范围。旧上界是日期边界，不能沿用到契约区间。
    if span == f">={_FIRST},<2027.01.01.1":
        low = "1.0.0"
    elif provider == _FS and span == f">={_SNAPSHOT},<2027.01.01.1":
        # 561e13c4 在 __init__.py 新增 read_snapshot，原 snapshot 已存在。
        low = "1.1.0"
    else:
        raise ValueError(f"unverified lower bound: {provider} {span}")
    if usage.get("symbol") == "read_snapshot":
        low = "1.1.0"
    bounds = f"[{low}, 2.0.0)"
    if not pkg.matches(source["version"], span):
        raise ValueError(f"provider outside legacy range: {provider}")
    # 首版契约以 c548dc7f 实际公开集合为准。Filesystem 有两个可区分的历史集合。
    baseline = dict(ref="c548dc7f", release=source["version"], contract=low)
    if provider == _FS:
        baseline.update(ref="561e13c4" if low == "1.1.0" else "561e13c4^",
                        release=_SNAPSHOT if low == "1.1.0" else _FIRST)
    if "status" in usage:
        baseline["status"] = usage["status"]
    return bounds, baseline


def convert(root):
    """返回逐边依据。全部身份、资源、依赖校验成功后才写入。"""
    root = Path(root).resolve()
    if root == Path(__file__).resolve().parents[2]:
        raise ValueError("use an isolated copy")
    packages = {}
    for top in ("modules", "skills"):
        for path in sorted((root / top).rglob("manifest.yaml")):
            if path.resolve() != path:
                raise ValueError(f"redirected manifest: {path}")
            stamp, content = filesystem.read_snapshot(root, path.relative_to(root))
            old = pkg.parse_manifest(content)
            key, data = _baseline(old)
            if key in packages or path.parent != root / (key[0] + "s") / key[1]:
                raise ValueError(f"unexpected identity: {key}")
            packages[key] = path, stamp, old, data

    # 先校验运行边界再扫描消费点。旧日期约束在逐边读取后才转换。
    for path, _, _, data in packages.values():
        pkg.validate_v2(dict(data, dependencies={}, dev_dependencies={}, capabilities={}), path.parent)
    evidence = []
    for key, (path, _, _, data) in packages.items():
        for group, deps in pkg.dependency_groups(data):
            for name, span in deps.items():
                if ("module", name) not in packages:
                    raise ValueError(f"missing provider: {name}")
                target, _, source, provider = packages["module", name]
                usage = _usage(root, path, data, group, name)
                if usage["kind"] == "call":
                    api = target.parent / provider["exports"]["api"]
                    definitions = ast.parse(api.read_bytes()).body
                    if not any(isinstance(node, ast.FunctionDef) and node.name == usage["symbol"]
                               for node in definitions):
                        raise ValueError(f"missing public function: {name}.{usage['symbol']}")
                deps[name], baseline = _bounds(name, span, source, usage)
                if not pkg.satisfies(provider["contract"], deps[name]):
                    raise ValueError(f"incompatible provider: {name}")
                evidence.append(dict(consumer=key, group=group, provider=name, legacy=span,
                                     release=source["version"], exports=source["exports"],
                                     interval=deps[name], usage=usage, baseline=baseline))
        pkg.validate_v2(data, path.parent)
    for path, stamp, _, data in packages.values():
        content = yaml.safe_dump(data, sort_keys=False, allow_unicode=True).encode()
        filesystem.replace(root, path.relative_to(root), stamp, content)
    return evidence
