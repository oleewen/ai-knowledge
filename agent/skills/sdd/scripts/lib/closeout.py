"""Confirm the original task once under the evidence writer lock."""
from argparse import Namespace
from contextlib import ExitStack
import errno
import json
import os
from pathlib import Path

from . import config
from .evidence_core import stage, store
from .workspace import locked


def verify_batch(locks, task, delivery):
    from .archive import _approved_records, _check_batch
    from .cleanup import _branch_gone, _plan, _tree_gone
    from .recovery.baseline import git

    root = Path.cwd()
    scope = json.loads(os.environ.get("SDD_ARCHIVE_TASK", "{}"), object_pairs_hook=stage.unique_fields)
    context = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"), object_pairs_hook=stage.unique_fields)
    if (not isinstance(scope, dict) or not isinstance(context, dict)
            or type(scope.get("sequence")) is not int
            or scope != dict(workspace=str(root), task=task, sequence=scope["sequence"])):
        raise ValueError("缺少原任务归档交接")
    rows, done, basis, progress = _approved_records(scope, context, delivery)
    if done != len(rows) or len(basis["basis"]) != 2:
        raise ValueError("全批归档或清理范围未核实")
    _check_batch(None, locks, context, rows, done)
    resources = json.loads(basis["basis"][1], object_pairs_hook=stage.unique_fields)
    sources = {row["source"]: row for row in rows}
    try:
        if _plan(root, resources, sources) != progress:
            raise ValueError("清理进度未闭合")
        if resources and git(root, "rev-parse", "HEAD") != basis["version"]:
            raise ValueError("交付版本变化")
        for item in resources:
            if not _tree_gone(root, item) or not _branch_gone(root, item):
                raise ValueError("清理现场变化")
            git(root, "merge-base", "--is-ancestor", item["head"], basis["version"])
    except (KeyError, TypeError, AttributeError, RuntimeError) as exc:
        raise ValueError("清理现场未核实") from exc


def complete(args, folder, data, records, gap):
    delivery = [r for r in records if r["stage"] == "delivery"]
    terminal = [r for r in delivery if r["result"] in ("completed", "terminated")]
    if terminal:
        last = records[-1]
        if gap or terminal != [last] or any(last[k] != v for k, v in data.items()):
            raise ValueError("交付终点冲突")
        return dict(ok=True, task=args.task, sequence=last["sequence"], written=False,
                    path=str(folder / f"{last['sequence']:08d}.md"))

    from .archive import current_delivery

    delivery = current_delivery(delivery)
    if any(stage.input_digest(r) != stage.input_digest(data) for r in delivery):
        raise ValueError("交付版本或依赖变化")
    if delivery and (delivery[0]["result"] != "pending" or delivery[-1]["result"] != "progress"):
        raise ValueError("先核实并补录逐项进度")
    with ExitStack() as locks:
        if "SDD_ARCHIVE_TASK" in os.environ or any(
                is_preflight(r["basis"][0]) for r in delivery):
            verify_batch(locks, args.task, delivery)
        elif delivery:
            items = delivery[0]["basis"]
            progress = [r["basis"] for r in delivery[1:] if r["result"] == "progress"]
            if (any(r["result"] not in ("progress", "failed", "interrupted") for r in delivery[1:])
                    or len(set(items)) != len(items) or progress != [[item] for item in items]):
                raise ValueError("逐项进度与批准清单不符")
        receipt = stage.append(args, folder, data.copy(), records, gap)
        history, incomplete = stage.read_records(folder)
    if incomplete or history != records + [dict(data, task=folder.name, sequence=receipt["sequence"])]:
        raise ValueError("完成补录未核实，保留现场")
    return receipt


def is_preflight(value):
    try:
        rows = json.loads(value)
    except ValueError:
        return False
    return isinstance(rows, list) and any(isinstance(row, dict) and "source" in row for row in rows)


def project_enabled(workspace, preferences):
    """Check the supplied selection against a stable project snapshot."""
    if preferences.get("process_improvement") is not True:
        return False
    try:
        _, raw = config.filesystem.read_identity(workspace, ".sdd/config.yaml")
    except FileNotFoundError:
        return False
    project = config.yaml.loads(raw, string_keys=True)
    return isinstance(project, dict) and project.get("process_improvement") is True


def claim_action(folder):
    # The task directory disappears with temporary evidence. Leave the formal
    # history and its parent receipt vector untouched.
    with store.directory(folder) as fd:
        try:
            store.attribute(fd, "retro")
        except OSError as exc:
            if exc.errno not in (errno.ENODATA, getattr(errno, "ENOATTR", -1)):
                raise
            store.attribute(fd, "retro", b"1")
            return True
    return False


def retro_action(workspace, receipt, preferences, request, *, available):
    """Consume one confirmed receipt before temporary evidence cleanup."""
    if (request not in ("full", "/sdd /retro") or not receipt.get("ok")
            or receipt.get("written") is not True):
        return None
    root = Path(workspace)
    evidence = root / ".sdd" / "evidence"
    combined = request == "/sdd /retro"
    try:
        with locked(evidence):
            history = stage.execute(Namespace(action="evidence-read", workspace=root,
                                              task=receipt["task"], current=False))
            records = history["records"]
            if (history.get("incomplete") or not records or len(records) != receipt["sequence"]
                    or records[-1]["stage"] != "delivery" or records[-1]["result"] != "completed"):
                return None
            if not project_enabled(root, preferences):
                return "未开启过程改进。" if combined else None
            if not claim_action(evidence / receipt["task"]):
                return None
    except (ValueError, OSError, config.filesystem.Conflict):
        return None
    if not available:
        return "缺少 retro 入口。"
    return "handoff" if combined else "如需复盘，请显式调用 /sdd /retro。"
