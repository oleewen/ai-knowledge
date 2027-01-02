"""Read-only SDD acceptance decisions."""
import hashlib
import json
import platform
import subprocess
from pathlib import Path
import os

import yaml

from .evidence_core.requirements import _requirements, _ticket, _validate, check_round, evidence_bytes, evidence_record
from .evidence_core.stage import compliant
from .tickets import Snapshot, inspect_feature, parse_markdown, yaml_blocks
from .workspace import export_materials, read_record, snapshot as file_snapshot


def requirements_digest(feature, issue=None):
    if issue is None and not any((feature / "issues").glob("*.md")):
        digest = hashlib.sha256()
        for name in ("spec.md", "design.md"):
            version = file_snapshot(feature / name)
            if version:
                digest.update(name.encode() + version[2].encode())
        return digest.hexdigest()
    return _requirements(Snapshot(feature), issue)[0]


def _pilot(feature, owner, context):
    # Recovery imports acceptance for its own final evidence check.
    from .recovery.baseline import checkout, digest, git, signed_record
    from .tickets import execution_records

    token = os.environ.get("SDD_TOKEN", "")
    if not owner or not token or digest(token.encode()) != owner["proof"]:
        raise ValueError("试点须有有效占用和调度凭据")
    root = Path(owner["workspace"])
    if context.get("workspace", str(root)) != str(root):
        raise ValueError("试点路径与占用不符")
    if not context.get("version"):
        raise ValueError("试点须提供完整 version")
    key = context["pilot_issue"]
    if not isinstance(key, str) or not key:
        raise ValueError("缺少试点工单编号")
    view = Snapshot(feature)
    ticket = view.get(view.resolve(key)).header
    claim = ticket.get("claim") or {}
    if (not signed_record(token, key, claim) or claim.get("run") != owner["run"]
            or claim.get("workspace") != str(root)):
        raise ValueError("试点认领归属不符")
    anchor = execution_records(feature).get(claim.get("signature"))
    if (ticket["id"] != key or ticket["status"] not in ("claimed", "implemented", "resolved")
            or not signed_record(token, claim.get("signature"), anchor)
            or anchor.get("issue") != key):
        raise ValueError("试点执行基线缺失或归属不符")
    if anchor["requirements"] != _requirements(view, key)[0]:
        raise ValueError("试点需求变化")
    proof = anchor["evidence"]
    if digest(export_materials(feature, [proof])[proof]) != anchor["sha256"]:
        raise ValueError("基线证据变化")

    common = git(feature, "rev-parse", "--path-format=absolute", "--git-common-dir")
    expected = anchor["integration"]
    if common != expected["common"]:
        raise ValueError("试点要求工单与候选同仓")
    if git(root, "branch", "--show-current") != expected["branch"]:
        raise ValueError("候选分支不符")
    registered = git(feature, "worktree", "list", "--porcelain", "-z").split("\0\0")
    if (checkout(root) != expected or not any(
            entry.startswith(f"worktree {root}\0") for entry in registered)):
        raise ValueError("候选路径替换或工作树未登记")
    if Path(expected["git_dir"]).samefile(common):
        raise ValueError("试点禁止使用 Git 主工作树作为候选")
    if feature.is_relative_to(root):
        raise ValueError("试点须使用独立候选工作树")
    context["workspace"] = str(root)


def _checkout(feature, context):
    """Select a checkout without treating historical claims as current authority."""
    lease = feature / ".sdd-owner"
    owner = read_record(lease, file_snapshot(lease))
    workspace = None
    if owner:
        workspace = Path(owner["workspace"])
        if owner["feature"] != str(feature) or not workspace.is_dir() or workspace.resolve() != workspace:
            raise ValueError("集成工作区归属不明或不可访问")
        writer = workspace / ".sdd-writer"
        if read_record(writer, file_snapshot(writer)) != owner:
            raise ValueError("集成工作区归属冲突")
    if "pilot_issue" in context:
        _pilot(feature, owner, context)
    if "workspace" in context:
        supplied = context["workspace"]
        if not isinstance(supplied, str) or not Path(supplied).is_absolute():
            raise ValueError("候选工作区须为绝对路径")
        candidate = Path(supplied).resolve(strict=True)
        if not candidate.is_dir() or (workspace and workspace != candidate):
            raise ValueError("候选工作区与集成工作区冲突或不可访问")
        workspace = candidate

    directory = feature.parent
    if workspace is None:
        return next((p for p in (directory, *directory.parents) if (p / ".git").exists()), None)

    # Carry an external checkout through single-update's automatic release.
    if "workspace" in context or not feature.is_relative_to(workspace):
        context["workspace"] = str(workspace)
    if (workspace / ".git").exists():
        return workspace
    if any((p / ".git").exists() for p in workspace.parents):
        raise ValueError("请指定 Git 工作区根目录")
    return None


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
    if feature is None:
        workspace = context.get("workspace")
        if not isinstance(workspace, str) or not Path(workspace).is_absolute() or "pilot_issue" in context:
            raise ValueError("无活动产物须提供实际工作区")
        root = Path(workspace).resolve(strict=True)
        if not root.is_dir() or any((root / ".sdd").glob("spec-*")):
            raise ValueError("须先定位活动产物")
        if not (root / ".git").exists():
            if any((p / ".git").exists() for p in root.parents):
                raise ValueError("请指定 Git 工作区根目录")
            root = None
    else:
        feature = feature.resolve()
        root = _checkout(feature, context)
    if root is not None:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SDD_"))}

        def git(*args):
            proc = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                                   "-C", root, *args], env=env, capture_output=True)
            if proc.returncode:
                raise ValueError("无法核实工作区版本或变化")
            return proc.stdout

        paths = ("--", ".", ":(exclude,literal).sdd-writer",
                 ":(exclude,literal).sdd/evidence")
        if feature is not None and feature.is_relative_to(root):
            exclude = feature.parent if feature.parent.name == ".sdd" else feature
            paths += (":(exclude,literal)" + exclude.relative_to(root).as_posix(),)
        version = git("rev-parse", "--verify", "HEAD").decode().strip()
        options = ("--ignore-submodules=none",) if "pilot_issue" in context else ()
        changes = git("status", "--porcelain=v1", "-z", "-uall", *options, *paths)
        # The feature exclusion can cover all of .sdd. Check temporary
        # evidence separately, including ignored files and tracked changes.
        scope = ("--", ".sdd/evidence")
        changes += git("status", "--porcelain=v1", "-z", "-uno", *scope)
        unknown = [name for name in git("ls-files", "--others", "-z", *scope).split(b"\0")
                   if name and not compliant(root, os.fsdecode(name))]
        changes += b"".join(b"?? " + name + b"\0" for name in unknown)
        dirty = "clean"
        if changes and "pilot_issue" in context:
            raise ValueError("候选工作区为脏树")
        if changes:
            digest = hashlib.sha256(changes)
            for flags in (("--cached",), ()):
                digest.update(git("diff", "--no-ext-diff", "--no-textconv", "--binary", *flags, *paths))
                digest.update(git("diff", "--no-ext-diff", "--no-textconv", "--binary", *flags, *scope))
            others = git("ls-files", "--others", "--exclude-standard", "-z", *paths)
            for name in others.split(b"\0") + unknown:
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


def _direct(feature, context):
    from .state import checkpoint

    if context.get("published_issues") != []:
        raise ValueError("须确认从未发布工单")
    if feature is None:
        record = context.get("direct")
        if (not isinstance(record, dict) or record.get("references")
                or record.get("workspace") != context["workspace"]):
            raise ValueError("缺少当前工作区直接验证记录")
        digest = None
    else:
        if (any(os.path.lexists(feature / name) for name in
                ("issues", "execution.yaml", ".sdd-recovery.json"))
                or checkpoint(feature, {})[1]):
            raise ValueError("存在工单痕迹，须核实丢票")
        content = evidence_bytes(feature, "evidence/acceptance.md").replace(b"\r\n", b"\n")
        record = evidence_record(yaml_blocks(content, parse_markdown(content)))
        digest = requirements_digest(feature)
    if (context.get("verified") is not True or type(record.get("format_version")) is not int
            or record["format_version"] != 1):
        raise ValueError("缺少直接验证确认")
    for field in ("no_tickets", "inputs", "scope", "verifier"):
        value = context.get(field)
        if not isinstance(value, str) or not value.strip() or record.get(field) != value:
            raise ValueError(f"无票验收依据不匹配 {field}")
    results = record.get("results")
    if not isinstance(results, list) or not results:
        raise ValueError("缺少直接实测结果")
    _validate(feature, record, digest, len(results), context, True)


def _final(snapshot, statuses, context):
    from .review import reconcile

    feature = snapshot.feature
    report = "evidence/acceptance.md"
    single = len(statuses) == 1
    path = feature / report
    if single and not (path.exists() or path.is_symlink()):
        key = next(iter(statuses))
        _ticket(snapshot, key, context, True)
        record = evidence_record(snapshot.get(snapshot.resolve(key)).blocks)
        return reconcile(snapshot, context, {key: record}, record)
    records = {}
    for key in statuses:
        if key not in snapshot.accepted:
            _ticket(snapshot, key, None, False)
        records[key] = evidence_record(snapshot.get(snapshot.resolve(key)).blocks)
    content = evidence_bytes(feature, report).replace(b"\r\n", b"\n")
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
    if record.get("same_round") or any(item.get("same_round") for item in records.values()):
        context = dict(context, same_round=True)
    _validate(feature, record, _requirements(snapshot, None)[0], None, context, True, ids=statuses)
    reconcile(snapshot, context, records, record)
    for item in records.values():
        check_round(item, context)
    equivalence = record.get("equivalence", {})
    changed = {key for key, item in records.items()
               if any(item[k] != record[k] for k in ("version", "dirty", "environment"))}
    if (not isinstance(equivalence, dict) or not changed <= equivalence.keys() <= statuses.keys()
            or any(not isinstance(v, str) or not v.strip() for v in equivalence.values())):
        raise ValueError("缺少逐票等效性依据")


def acceptance_errors(feature, issue=None, *, context=None, snapshot=None, graph=None, final=False):
    """Return blocking diagnostics for a proposed resolution or final delivery."""
    from .review import reconcile

    try:
        snapshot = snapshot or Snapshot(feature)
        context = current_context(feature, context)
        if feature is None:
            if issue is not None or graph is not None:
                raise ValueError("有票须定位活动目录")
            _direct(None, context)
        elif issue is not None:
            # The original single claim retains its review obligations after new tickets arrive.
            header = snapshot.get(snapshot.resolve(issue)).header
            if "pilot_issue" in context and context["pilot_issue"] != header["id"]:
                raise ValueError("试点工单与验收目标不符")
            claim = header.get("claim")
            if isinstance(claim, dict) and claim.get("single") is True:
                final = True
            _ticket(snapshot, issue, context, final)
            record = evidence_record(snapshot.get(snapshot.resolve(issue)).blocks)
            single = final and len(list((feature / "issues").glob("*.md"))) == 1
            reconcile(snapshot, context, {header["id"]: record}, record if single else None)
            if final:
                report = feature / "evidence/acceptance.md"
                if ((report.exists() or report.is_symlink())
                        and len(list((feature / "issues").glob("*.md"))) == 1):
                    _final(snapshot, {header["id"]: "resolved"}, context)
        else:
            graph = graph or inspect_feature(feature, snapshot=snapshot)
            if graph["ok"] and not graph["statuses"]:
                _direct(feature, context)
                return []
            expected = context.get("published_issues")
            if (not isinstance(expected, list) or not all(isinstance(k, str) for k in expected)
                    or sorted(expected) != sorted(graph["statuses"])):
                raise ValueError("已发布工单与现存工单不符")
            if not graph["ok"] or set(graph["statuses"].values()) != {"resolved"}:
                raise ValueError("工单未全部完成")
            if any(line.startswith("SDD-Integration-") for key in graph["statuses"]
                   for line in snapshot.get(snapshot.resolve(key)).evidence.splitlines()):
                from .completion import whole
                context = whole(feature, graph, context, snapshot)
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
        if os.path.lexists(feature / "evidence/acceptance.md"):
            errors = acceptance_errors(feature, snapshot=snapshot, graph=graph)
            state = "verifying" if errors else "completed"
        else:
            state = "draft"
    elif statuses == {"pending"}:
        state = "ready"
    elif statuses == {"resolved"}:
        errors = acceptance_errors(feature, snapshot=snapshot, graph=graph if snapshot else None)
        state = "verifying" if errors else "completed"
    elif statuses <= {"resolved", "integrated"} and all(
            key in graph["integrated_heads"] for key, state in graph["statuses"].items()
            if state == "integrated"):
        state = "verifying"
    elif graph["ready"] or statuses & {"claimed", "implemented"}:
        state = "implementing"
    else:
        state = "blocked"
    return dict(graph, state=state, acceptance_errors=errors)
