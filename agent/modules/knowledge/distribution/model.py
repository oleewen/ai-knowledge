"""Read pinned candidate model contracts independently of content release numbers."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from .publishing import library_approval_digest as digest

SCHEMA = "agent/modules/knowledge/ontology/model/schemas/definitions.json"
TOOL = Path(__file__).resolve().parents[1] / "ontology/model/schemas/definitions.json"


def _read(raw):
    value = json.loads(raw)
    if (not isinstance(value, dict) or not isinstance(value.get("version"), str)
            or not re.fullmatch(r"definitions-[1-9][0-9]*", value["version"])
            or not all(isinstance(value.get(k), dict) for k in ("types", "ownership", "relations"))
            or not value.get("path")):
        raise ValueError("模型版本或结构不明")
    return value


def _source(source, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("模型须指定完整提交")
    git = ["git", "-C", source]
    if subprocess.run([*git, "merge-base", "--is-ancestor", commit, "HEAD"], capture_output=True).returncode:
        raise ValueError("模型提交不在来源历史中")
    if not subprocess.check_output([*git, "ls-tree", commit, "--", SCHEMA]):
        return None
    return _read(subprocess.check_output([*git, "show", f"{commit}:{SCHEMA}"]))


def initial(source, commit):
    tool = _read(TOOL.read_bytes())
    model = _source(source, commit)
    if model and model != tool:
        raise ValueError("安装来源模型与工具不符，请核实或升级 Agent")
    # A layers-only publication uses the explicitly fingerprinted bundled schema.
    return dict(MODEL_VERSION=tool["version"], MODEL_SHA256=digest(tool),
                MODEL_COMMIT=commit if model else "bundled")


def _additions(old, new):
    """Only proven optional extensions. Changes to existing rules require migration."""
    if dict(old, version=new["version"], relations=new["relations"],
            attributes=new.get("attributes")) != dict(new, attributes=new.get("attributes")):
        return None
    added = []
    for section in ("relations", "attributes"):
        before, after = old.get(section, {}), new.get(section, {})
        for kind in before.keys() | after.keys():
            fields = after.get(kind, {})
            previous = before.get(kind, {})
            if any(fields.get(key) != rule for key, rule in previous.items()):
                return None
            for key in fields.keys() - previous.keys():
                rule = fields[key]
                if section == "relations" and rule.get("min") != 0:
                    return None
                if section == "attributes" and rule.get("required", False) is not False:
                    return None
                added.append(f"{kind}.{key}")
    return sorted(added)


def _renames(source, commit, old, new, added):
    path = "agent/modules/knowledge/distribution/renames.json"
    git = ["git", "-C", source]
    if not subprocess.check_output([*git, "ls-tree", commit, "--", path]):
        return {}
    mapping = json.loads(subprocess.check_output([*git, "show", f"{commit}:{path}"]))
    aliases = mapping.get(old["version"], {}).get(new["version"], {})
    for previous, current in aliases.items():
        kind, _, name = previous.partition(".")
        if (not name or current not in added or not current.startswith(kind + ".")
                or previous == current):
            raise ValueError("旧称映射与目标模型不符")
    return aliases


def compare(cfg, source, target, selected):
    try:
        tool = _read(TOOL.read_bytes())
        origin = cfg.get("MODEL_COMMIT", cfg["BASELINE_COMMIT"])
        old = tool if origin == "bundled" else _source(source, origin)
        if (not old or cfg.get("MODEL_VERSION") != old["version"]
                or cfg.get("MODEL_SHA256", "" if origin == "bundled" else digest(old)) != digest(old)):
            raise ValueError("实例模型基线缺失或不符")
        # A separately accepted model may be newer than the chosen content release.
        commit = selected or target
        if not selected and origin != "bundled" and origin != target and not subprocess.run(
                ["git", "-C", source, "merge-base", "--is-ancestor", target, origin],
                capture_output=True).returncode:
            commit = origin
        new = _source(source, commit)
        if new is None and not selected and origin == "bundled":
            new, commit = tool, "bundled"
        if not new:
            raise ValueError("目标模型缺失")
        info = dict(current=old["version"], target=new["version"], commit=commit,
                    sha256=digest(new), tool=tool["version"], tool_sha256=digest(tool))
        if old["version"] == new["version"] and old != new:
            raise ValueError("同版模型内容冲突")
        added = _additions(old, new)
        if added is None:
            return dict(info, route="federation", reason="不兼容，交联邦迁移")
        if new != tool:
            return dict(info, route="upgrade-agent", reason="请先升级 Agent 并核对目标模型")
        if old == new:
            return dict(info, route="same")
        return dict(info, route="compatible", added=added, renames=_renames(source, commit, old, new, added))
    except (ValueError, AttributeError, TypeError, OSError, subprocess.CalledProcessError) as error:
        return dict(route="diagnostic", reason=str(error))


def build_plan(root, plan, output, upstream=(), repositories=None):
    """Pin the consumer. Only kn-build owns writes to the derived directory."""
    if not (root / ".git").exists():
        raise ValueError("单库构建须固定消费库 Git 提交")
    commit = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
    doc = plan["doc"]
    added = plan["model"]["added"]
    kinds = {key.split(".", 1)[0] for key in added}
    affected = []
    corrections, mentions = [], []
    for path, state in plan["guards"].items():
        if not path.startswith(f"{doc}/knowledge/") or "/chapters/" not in path or not path.endswith(".md"):
            continue
        if not state or "sha256" not in state:
            raise ValueError("构建章节不是普通文件")
        text = (root / path).read_text()
        declared = set(re.findall(r"^- 类型[:：]\s*(\S+)", text, re.M))
        if not declared or declared & kinds:
            affected.append(path)
        for old, target in plan["model"]["renames"].items():
            kind, name = old.split(".", 1)
            token = re.escape(name)
            for number, line in enumerate(text.splitlines(), 1):
                if not re.search(rf"(?<![\w-]){token}(?![\w-])", line):
                    continue
                hit = dict(path=path, line=number, text=line, old=old, target=target)
                field = re.match(rf"^- (?:属性|关系) ({token})[:：]", line)
                if field and declared == {kind}:
                    start, end = field.span(1)
                    hit["replacement"] = line[:start] + target.split(".", 1)[1] + line[end:]
                    corrections.append(hit)
                else:
                    mentions.append(hit)
    folder = str(Path(output).absolute()) if output else ""
    pinned = []
    for spec in upstream:
        path, _, rev = spec.rpartition("@")
        if not path or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", rev):
            raise ValueError("上游须指定路径和完整提交")
        pinned.append(f"{Path(path).absolute()}@{rev}")
    pinned.sort()
    sources = {}
    for name, path in sorted((repositories or {}).items()):
        if not name or "=" in name or not path:
            raise ValueError("构建来源须指定名称和路径")
        sources[name] = str(Path(path).absolute())
    args = [arg for spec in pinned for arg in ("--upstream", spec)]
    for name, path in sources.items():
        args.extend(["--source", f"{name}={path}"])
    commands = [["kn-build", "chapters", action, "--root", str(root / doc),
                 "--output", folder or "<隔离输出目录>", "--commit", commit, *args]
                for action in ("build", "validate")] if affected else []
    return dict(commit=commit, affected=affected, commands=commands, added=added, output=folder,
                upstream=pinned, repositories=sources, corrections=corrections, mentions=mentions)


def verify_output(output, expected):
    from modules.core.foundation.common.filesystem import transaction as tx

    paths = {str(p.relative_to(output)) for p in output.rglob("*") if p.is_file() or p.is_symlink()}
    if paths != expected.keys() or tx.pending(output):
        raise ValueError("派生目录存在缺失、多余文件或未完成事务")
    states = tx.snapshot(output, sorted(paths))
    for path, content in expected.items():
        if (states[path] or {}).get("sha256") != hashlib.sha256(content).hexdigest():
            raise ValueError(f"派生产物与指定版本不符: {path}")
    return states


def verified_build(root, plan):
    work = plan["build_plan"]
    if not work["commands"]:
        return {"affected": []}
    if not work["output"]:
        raise ValueError("缺少独立构建输出目录")
    output = Path(work["output"])
    doc = root / plan["doc"]
    if (not output.is_dir() or output.resolve() != output or output.is_relative_to(doc.resolve())
            or doc.resolve().is_relative_to(output)):
        raise ValueError("请选择独立且无链接的派生目录")
    try:
        from modules.knowledge.authoring.production.build import chapters
    except ImportError as error:
        raise ValueError("缺少章节构建接口，请升级 Agent") from error
    entities, model, origin = chapters.resolve(
        doc, work["commit"], work.get("upstream", []), work.get("repositories", {}))
    if (origin["validation"] != "full" or origin["commit"] != work["commit"]
            or digest(model) != plan["model"]["sha256"]):
        raise ValueError("构建模型或完整校验不符")
    if any(e["status"] == "待核实" for item in entities.values() for e in item["evidence"]):
        raise ValueError("构建来源待核实")
    for item in entities.values():
        row = item["declaration"]
        for old in plan["model"]["renames"]:
            kind, name = old.split(".", 1)
            if kind == row["type"] and any(name in row.get(k, {}) for k in ("attributes", "relations")):
                raise ValueError(f"结构化旧称未修正: {old}")
    expected = chapters.render(entities, model, origin)
    return verify_output(output, expected)
