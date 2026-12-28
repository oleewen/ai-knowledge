"""一次性转换 01 盘点的旧清单。仅对隔离的 agent 副本调用 convert(root)。"""
import ast
import hashlib
import json
import os
from pathlib import Path

from dev.tooling.finalize_packages import write_batch

from modules.core.development import packaging as pkg
from modules.core.foundation.common import filesystem


# c548dc7f 已审核的 Ontology CLI 入口。调用仍在文件中不代表该命令可达。
_ONTOLOGY_CLI_SHA256 = "3c4fc3c33e7c7e54cf834c9bec62cace0afeb194393bcc9b6ae598303d33ed99"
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


# 仅对 c548dc7f 已逐包隔离验证的消费者移除指定直连。清单语义或运行文件变化则保留。
_PRUNE = {
    ("skill", "sdx-test"): (
        "sdx/shared", "eb73c614ae7650f85fdd4c16fb94a74e66b5930b2a71361fda3bf1d866835204"),
    ("skill", "sdx-architecture"): (
        "sdx/decision", "05488e07eafeaaba90c28afde4fbc20d80bb9209b4b98fc71b6f78ab6af2de07"),
    ("skill", "kn-extract"): (
        "knowledge/authoring/authoring/governance", "f1f5fb4c04e7ab5bdf4eddc8b1c21b4a6d3498fe70877a3e8801103f366341f1"),
    ("module", "knowledge/instance/document"): (
        "core/foundation/common/markdown", "86c01d28b58737f806061db9d5c2aed0193a2153d59d6be192f0694bc97eaf16"),
    ("module", "knowledge/authoring/maintenance/merge"): (
        "knowledge/ontology/model", "c520e10644b44486db49bae7de466d19f19faddc9dd77d17db74f50b2c55fd20"),
    ("module", "knowledge/authoring/maintenance/revise"): (
        "knowledge/ontology/model", "1cb3aa5d86f5a347091b85b71d4147e790c425c903478bb8a1b3185fb5060ee7"),
    ("module", "knowledge/authoring/production/archive"): (
        "knowledge/ontology/model", "e73f6a6be95012a46c9c8c042767ce6f303896c5c752d8cc11846dac62d8ab8f"),
    ("module", "knowledge/authoring/production/distill"): (
        "knowledge/ontology/model", "91e4518776497c96fe0a1ddd30720646e75d36b3e663e6a2a3d10f1beba4a144"),
    ("module", "knowledge/authoring/production/extract"): (
        "knowledge/ontology/model", "8840884d99beac136513246de1b7dba60df0718090d96c6f901d8d0926066898"),
    ("module", "knowledge/authoring/maintenance/tag"): (
        "knowledge/authoring/authoring/governance", "7352f0a0d03ffd5923ed73f2ede3f3eae367449e50567346b89d46e82938054f"),
}


def _fingerprint(path, old):
    digest = hashlib.sha256(json.dumps(old, sort_keys=True).encode())
    for file in _files(path, old["distribution"]["include"]):
        digest.update(file.relative_to(path.parent).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


_SHARED = {
    "sdx-decision": "ADR-*.md", "sdx-domain-division": "DOMAIN-MAP.md",
    "sdx-fsd": "FSD-*.md", "sdx-solution": "SOLUTION-*.md",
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
        if owner in {"sdx-decision", "sdx-domain-division"}:
            return proof("text-contract", *refs, cite("modules/sdx/shared/README.md", "领域与 ADR 独立编号"))
        if owner == "sdx-solution":
            return proof("text-contract", *refs, cite("modules/sdx/shared/contracts/identity.md", "`SOLUTION`"))
        if owner == "sdx-fsd":
            return proof("transitive", *refs,
                         cite(local / "scripts/fsd.py", "from modules.sdx import architecture"),
                         cite("modules/sdx/architecture/__init__.py", "from .handoff import"),
                         cite("modules/sdx/architecture/handoff.py", "from modules.sdx.shared import ArtifactReference"))
        return proof("design", *refs)
    if owner == "kn-build" and provider == "knowledge/indexing/blocks":
        return proof("transitive", cite(local / "scripts/build.py", "navigation.patch_index_guide("),
                     cite("modules/knowledge/indexing/navigation/__init__.py", "from modules.knowledge.indexing import blocks"),
                     cite("modules/knowledge/indexing/blocks/__init__.py", "def update_block("))
    return None


def _function(file, symbol):
    for node in ast.parse(file.read_bytes()).body:
        if isinstance(node, ast.FunctionDef) and node.name == symbol:
            return node
    raise ValueError(f"missing public function: {file}.{symbol}")


def _call(root, file, function, callee):
    for node in ast.walk(_function(file, function)):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == callee:
            return dict(file=str(file.relative_to(root)), line=node.lineno, symbol=callee.split(".")[-1])
    raise ValueError(f"missing {function} call: {callee}")


def _imported(file, module, symbol):
    for node in ast.walk(ast.parse(file.read_bytes())):
        if isinstance(node, ast.ImportFrom) and node.module == module:
            if any(alias.name == symbol and not alias.asname for alias in node.names):
                return
    raise ValueError(f"missing import: {module}.{symbol}")


def _ontology(root, path, data, feature, name, packages):
    provider = packages["module", name][3]
    if feature == "generate" and name == "knowledge/ontology/engine":
        script = path.parent / "scripts/generate.py"
        if script not in _files(path, data["distribution"]["include"]):
            raise ValueError("missing generate_artifacts entry")
        _imported(script, "modules.knowledge.ontology.engine.schema", "generate_artifacts")
        call = _call(root, script, "main", "generate_artifacts")
        if provider["exports"].get("schema") != "schema.py":
            raise ValueError("unpublished generate_artifacts")
        _function(root / "modules" / name / "schema.py", call["symbol"])
        return dict(kind="capability-call", **call)
    if feature in ("validate", "build"):
        engine = "knowledge/ontology/engine"
        command = path.parent / data["exports"]["command"]
        if hashlib.sha256(command.read_bytes()).hexdigest() != _ONTOLOGY_CLI_SHA256:
            raise ValueError(f"unreviewed ontology dispatch: {command}")
        if engine not in data["capabilities"][feature] or (
                packages["module", engine][3]["exports"].get("pipeline") != "pipeline.py"):
            raise ValueError(f"missing {feature} pipeline")
        pipeline = root / "modules" / engine / "pipeline.py"
        function = _function(command, "_execute_command")
        if not any(isinstance(n, ast.Assign) and ast.unparse(n) ==
                   "pipeline = importlib.import_module('modules.knowledge.ontology.engine.pipeline')"
                   for n in ast.walk(function)):
            raise ValueError(f"missing {feature} pipeline binding")
        symbol = "build_database" if feature == "build" else "validate_direct"
        call = _call(root, command, function.name, "pipeline." + symbol)
        _function(pipeline, symbol)
        if name == engine:
            return dict(kind="capability-call", **call)
        if feature == "build" and name == "knowledge/ontology/storage":
            if provider["exports"].get("build") != "build.py":
                raise ValueError("unpublished build_asserted_store")
            _function(root / "modules" / name / "build.py", "build_asserted_store")
            _imported(pipeline, "modules.knowledge.ontology.storage.build", "build_asserted_store")
            chain = [call, _call(root, pipeline, symbol, "_evaluate"),
                     _call(root, pipeline, "_evaluate", "persist_build")]
            return dict(kind="indirect-call", via=chain,
                        **_call(root, pipeline, "persist_build", "build_asserted_store"))
    raise ValueError(f"unsupported ontology capability: {feature} {name}")


_STACK = "core/engineering/stacks/"
_POLICIES = {
    "java-build": ("build-tools/maven", "languages/java", "maven-java.yaml", "release"),
    "spring-build": ("build-tools/maven", "frameworks/spring", "maven-spring.yaml", "java_minimum"),
    "spring-integration": ("middleware/dubbo", "frameworks/spring", "仅启用 Spring 集成时加入 Spring 依赖", "api_namespace"),
}


def _policy(root, path, data, feature, name, provider):
    owner, target, token, rule = _POLICIES[feature]
    if (data["name"], name) != (_STACK + owner, _STACK + target):
        raise ValueError(f"unexpected {feature} edge: {name}")
    entry = data["exports"]["policy"] if feature == "spring-integration" else "README.md"
    source = path.parent / entry
    rules = root / "modules" / name / provider["exports"]["rules"]
    profiles = pkg.parse_manifest(rules.read_bytes()).get("profiles")
    if not profiles or not all(rule in profile for profile in profiles.values()):
        raise ValueError(f"missing {feature} public rule: {rule}")
    for i, line in enumerate(source.read_text().splitlines(), 1):
        if token in line:
            return dict(kind="policy", file=str(source.relative_to(root)), line=i, text=line.strip(),
                        rules=str(rules.relative_to(root)), rule=rule, status="组合约定，未核实运行调用")
    raise ValueError(f"missing policy: {feature}")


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
    for key, (path, _, old, data) in packages.items():
        pkg.validate_v2(dict(data, dependencies={}, dev_dependencies={}, capabilities={}), path.parent)
        if key in _PRUNE:
            provider, fingerprint = _PRUNE[key]
            if _fingerprint(path, old) == fingerprint:
                data["dependencies"].pop(provider)
    evidence = []
    for key, (path, _, _, data) in packages.items():
        for group, deps in pkg.dependency_groups(data):
            for name, span in deps.items():
                if ("module", name) not in packages:
                    raise ValueError(f"missing provider: {name}")
                target, _, source, provider = packages["module", name]
                if group.startswith("capabilities.") and key == ("module", "knowledge/ontology/cli"):
                    usage = _ontology(root, path, data, group.split(".", 1)[1], name, packages)
                elif group.startswith("capabilities.") and group.split(".", 1)[1] in _POLICIES:
                    usage = _policy(root, path, data, group.split(".", 1)[1], name, provider)
                else:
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
    write_batch(root, {p: stamp for p, stamp, _, _ in packages.values()},
                {p: data for p, _, _, data in packages.values()})
    return evidence
