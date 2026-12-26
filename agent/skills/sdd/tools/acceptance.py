"""Read-only SDD acceptance decisions."""
import hashlib
import json
import platform
import subprocess
from pathlib import Path
import os

import yaml

from .evidence import _requirements, _ticket, _validate, evidence_record, verified_references
from .tickets import Snapshot, inspect_feature, parse_markdown, yaml_blocks
from .workspace import export_materials


def requirements_digest(feature, issue=None):
    return _requirements(Snapshot(feature), issue)[0]


def prerequisite_accepted(feature, issue, *, snapshot=None):
    return verified_references(snapshot or Snapshot(feature), issue) is not None


def current_context(feature, supplied=None):
    """Capture the checkout independently. Commands must come from this run."""
    if supplied is None:
        supplied = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"))
    if not isinstance(supplied, dict):
        raise ValueError("缺少当前上下文")
    context = supplied.copy()
    context.setdefault("environment", f"{platform.system()} {platform.machine()} Python {platform.python_version()}")
    commands = context.get("commands")
    if not isinstance(commands, str) or commands.strip().lower() in (
            "", "pending", "none", "skipped", "not run", "未执行", "未运行"):
        raise ValueError("必要验证未运行")
    required = context.get("required_commands", [])
    if not isinstance(required, list) or any(
            not isinstance(cmd, str) or not cmd.strip() or cmd not in commands.splitlines()
            for cmd in required):
        raise ValueError("必要命令未运行")
    if context.get("verified", True) is not True:
        raise ValueError("必要验证未通过")
    directory = feature.resolve().parent
    root = next((p for p in (directory, *directory.parents) if (p / ".git").exists()), None)
    if root is not None:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SDD_"))}

        def git(*args):
            proc = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                                   "-C", root, *args], env=env, capture_output=True)
            if proc.returncode:
                raise ValueError("无法核实工作区版本或变化")
            return proc.stdout

        exclude = directory if directory.name == ".sdd" else feature.resolve()
        paths = ("--", ".", ":(exclude,literal).sdd-writer",
                 ":(exclude,literal)" + exclude.relative_to(root).as_posix())
        version = git("rev-parse", "--verify", "HEAD").decode().strip()
        changes = git("status", "--porcelain=v1", "-z", "-uall", *paths)
        dirty = "clean"
        if changes:
            digest = hashlib.sha256(changes)
            for flags in (("--cached",), ()):
                digest.update(git("diff", "--no-ext-diff", "--no-textconv", "--binary", *flags, *paths))
            for name in git("ls-files", "--others", "--exclude-standard", "-z", *paths).split(b"\0"):
                if name:
                    path = root / os.fsdecode(name)
                    if path.is_symlink():
                        data = os.readlink(bytes(path))
                    elif path.is_file():
                        data = path.read_bytes()
                    else:
                        raise ValueError("无法核实未跟踪内容")
                    digest.update(hashlib.sha256(data).digest())
            dirty = digest.hexdigest()
        for field, actual in (("version", version), ("dirty", dirty)):
            if context.setdefault(field, actual) != actual:
                raise ValueError(f"现场不匹配 {field}")
    for field in ("version", "dirty", "environment"):
        if not isinstance(context.get(field), str) or not context[field].strip():
            raise ValueError(f"须显式提供 {field}")
    return context


def _final(snapshot, statuses, context):
    feature = snapshot.feature
    report = "evidence/acceptance.md"
    single = len(statuses) == 1
    path = feature / report
    if single and not (path.exists() or path.is_symlink()):
        return _ticket(snapshot, next(iter(statuses)), context, True)
    records = {}
    for key in statuses:
        if key not in snapshot.accepted:
            _ticket(snapshot, key, None, False)
        records[key] = evidence_record(snapshot.get(snapshot.resolve(key)).blocks)
    content = export_materials(feature, [report])[report].replace(b"\r\n", b"\n")
    record = evidence_record(yaml_blocks(content, parse_markdown(content)))
    if single:
        inline = next(iter(records.values()))
        if ("format_version" in inline or "format_version" in record
                or any(inline.get(k) != record.get(k) for k in
                       ("version", "dirty", "environment", "commands"))
                or any(k in inline and inline[k] != record.get(k)
                       for k in ("standards", "behavior", "scope", "limitations",
                                 "failures", "exceptions", "baseline"))):
            raise ValueError("单票报告冲突，须逐票授权迁移至 Evidence")
    _validate(feature, record, _requirements(snapshot, None)[0], None, context, True, ids=statuses)
    equivalence = record.get("equivalence", {})
    changed = {key for key, item in records.items()
               if any(item[k] != record[k] for k in ("version", "dirty", "environment"))}
    if (not isinstance(equivalence, dict) or not changed <= equivalence.keys() <= statuses.keys()
            or any(not isinstance(v, str) or not v.strip() for v in equivalence.values())):
        raise ValueError("缺少逐票等效性依据")


def acceptance_errors(feature, issue=None, *, context=None, snapshot=None, graph=None, final=False):
    """Return blocking diagnostics for a proposed resolution or final delivery."""
    try:
        snapshot = snapshot or Snapshot(feature)
        context = current_context(feature, context)
        if issue is not None:
            _ticket(snapshot, issue, context, final)
            if final:
                report = feature / "evidence/acceptance.md"
                if report.exists() or report.is_symlink():
                    _final(snapshot, {issue: "resolved"}, context)
        else:
            graph = graph or inspect_feature(feature, snapshot=snapshot)
            if not graph["ok"] or set(graph["statuses"].values()) != {"resolved"}:
                raise ValueError("工单未全部完成")
            _final(snapshot, graph["statuses"], context)
        return []
    except (ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        return [str(exc)]


def feature_status(feature, graph, *, snapshot=None):
    statuses = set(graph["statuses"].values())
    errors = []
    if not graph["ok"]:
        state = "blocked"
    elif not statuses:
        state = "draft"
    elif statuses == {"pending"}:
        state = "ready"
    elif statuses == {"resolved"}:
        errors = acceptance_errors(feature, snapshot=snapshot, graph=graph if snapshot else None)
        state = "verifying" if errors else "completed"
    elif graph["ready"] or statuses & {"claimed", "implemented"}:
        state = "implementing"
    else:
        state = "blocked"
    return dict(graph, state=state, acceptance_errors=errors)
