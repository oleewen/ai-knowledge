"""Coordinator-only cleanup under the original delivery receipt."""
from argparse import Namespace
from contextlib import ExitStack
import json
import os
from pathlib import Path

from .archive import _check_batch
from .evidence_core import stage
from .recovery.baseline import checkout, git
from .workspace import locked, read_record, snapshot


def _record(basis, result, action, message):
    folder = Path.cwd() / ".sdd" / "evidence" / basis["task"]
    args = Namespace(task=basis["task"], action="evidence-append", dry_run=False)
    data = dict(stage="delivery", version=basis["version"], dependencies=basis["dependencies"],
                result=result, basis=action, body=message)
    receipt = stage.process(args, folder, data=data.copy())
    records, gap = stage.read_records(folder)
    if gap or records[-1] != dict(data, task=args.task, sequence=receipt["sequence"]):
        raise ValueError("清理记录未核实")


def _released(path, expected):
    if (not expected or not path.is_file() or path.is_symlink()
            or tuple(expected) != snapshot(path) or read_record(path, tuple(expected)) is not None):
        raise ValueError(f"释放标记不符 {path}")


def _check_ref(root, resource, version):
    branch = resource["identity"]["branch"]
    git(root, "check-ref-format", "--branch", branch)
    ref = "refs/heads/" + branch
    path = Path(resource["identity"]["common"]) / ref
    if (branch == "main" or not resource["ref"] or not path.is_file()
            or tuple(resource["ref"]) != snapshot(path)
            or git(root, "rev-parse", "--verify", ref) != resource["head"]
            or git(root, "rev-parse", "HEAD") != version):
        raise ValueError(f"分支身份或交付版本变化 {ref}")
    git(root, "merge-base", "--is-ancestor", resource["head"], version)


def _verify_tree(root, item, row, version, *, marker):
    tree = Path(item["tree"])
    writer = tree / ".sdd-writer"
    identity = checkout(tree)
    if (identity != item["identity"] or identity["common"] != checkout(root)["common"]
            or identity["git_dir"] == identity["common"] or tree.resolve() != tree
            or root.is_relative_to(tree) or git(tree, "rev-parse", "HEAD") != item["head"]):
        raise ValueError(f"隔离树归属不符 {tree}")
    _check_ref(root, item, version)
    # Git status can omit assume-unchanged and skip-worktree entries.
    if any(entry and not entry.startswith("H ")
           for entry in git(tree, "ls-files", "-v", "-z").split("\0")):
        raise ValueError(f"隔离树索引无法证明洁净 {tree}")
    status = git(tree, "status", "--porcelain", "-z", "--untracked-files=all",
                 "--ignored", "--ignore-submodules=none")
    if marker:
        if status not in ("?? .sdd-writer\0", "!! .sdd-writer\0"):
            raise ValueError(f"隔离树有遗留材料或标记缺失 {tree}")
        _released(Path(row["target"]) / ".sdd-owner", row["materials"].get(".sdd-owner"))
        _released(writer, item["writer"])
    elif status or os.path.lexists(writer):
        raise ValueError(f"隔离树有遗留材料 {tree}")


def _registration(root):
    return git(root, "worktree", "list", "--porcelain", "-z").split("\0")


def _tree_gone(root, item):
    tree = Path(item["tree"])
    registered = "worktree " + str(tree) in _registration(root)
    admin = os.path.lexists(item["identity"]["git_dir"])
    if not registered and not admin and not os.path.lexists(tree):
        return True
    if not registered or not admin or not tree.is_dir():
        raise ValueError(f"隔离树重建或移除状态不明 {tree}")
    return False


def _branch_gone(root, item):
    ref = "refs/heads/" + item["identity"]["branch"]
    if "branch " + ref in _registration(root):
        raise ValueError(f"分支仍被检出 {ref}")
    return (ref not in git(root, "for-each-ref", "--format=%(refname)", ref).splitlines()
            and not os.path.lexists(Path(item["identity"]["common"]) / ref))


def _plan(root, resources, sources):
    if not isinstance(resources, list):
        raise ValueError("清理清单无效")
    trees, branches = [], []
    retained = checkout(root) if resources else None
    for item in resources:
        identity = item["identity"]
        tree = Path(item["tree"])
        branch = identity["branch"]
        git(root, "check-ref-format", "--branch", branch)
        common = retained["common"]
        if (not branch or branch.startswith("-") or branch != identity["branch"].strip()
                or item["source"] not in sources or identity["common"] != common
                or Path(identity["git_dir"]).parent != Path(common) / "worktrees"
                or not tree.is_absolute() or tree.resolve() != tree or root.is_relative_to(tree)
                or branch in ("main", retained["branch"]) or not item["ref"]
                or ["tree", str(tree)] in trees or ["branch", branch] in branches):
            raise ValueError(f"清理归属或范围不符 {tree}")
        if item["writer"] is not None:
            trees.append(["writer", str(tree / ".sdd-writer")])
        trees.append(["tree", str(tree)])
        branches.append(["branch", branch])
    return trees + branches


def _steps(root, resources, rows, version, progress):
    if resources and git(root, "rev-parse", "HEAD") != version:
        raise ValueError("交付版本变化")
    for item in resources:
        tree = Path(item["tree"])
        writer = tree / ".sdd-writer"
        marker = ["writer", str(writer)]
        removed = ["tree", str(tree)]
        if _tree_gone(root, item):
            if item["writer"] is not None and marker not in progress:
                raise ValueError(f"无法核实释放标记 {tree}")
            if removed not in progress:
                _check_ref(root, item, version)
                yield removed
            continue
        if removed in progress:
            raise ValueError(f"隔离树同名重建 {tree}")
        row = rows[item["source"]]
        with locked(tree):
            if item["writer"] is not None and marker not in progress:
                _verify_tree(root, item, row, version, marker=True)
                writer.unlink()
                if os.path.lexists(writer):
                    raise ValueError(f"释放标记重建 {writer}")
                yield marker
            _verify_tree(root, item, row, version, marker=False)
            git(root, "worktree", "remove", "--", str(tree))
            if not _tree_gone(root, item):
                raise ValueError(f"隔离树未移除 {tree}")
            yield removed
    for item in resources:
        branch = item["identity"]["branch"]
        removed = ["branch", branch]
        if not _tree_gone(root, item):
            raise ValueError(f"隔离树重建 {item['tree']}")
        git(root, "merge-base", "--is-ancestor", item["head"], version)
        if not _branch_gone(root, item):
            if removed in progress:
                raise ValueError(f"分支同名重建 {branch}")
            _check_ref(root, item, version)
            git(root, "branch", "-d", "--", branch)
            if not _branch_gone(root, item):
                raise ValueError(f"分支未移除 {branch}")
        if removed not in progress:
            yield removed


def cleanup_checklist():
    """Revalidate every archived item before processing the approved local resources."""
    root = Path.cwd()
    with ExitStack() as locks:
        rows, basis, progress = _check_batch(None, locks)
        by_source = {row["source"]: row for row in rows}
        if len(basis["basis"]) != 2:
            raise ValueError("缺少批准的清理范围")
        resources = json.loads(basis["basis"][1], object_pairs_hook=stage.unique_fields)
        try:
            plan = _plan(root, resources, by_source)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("缺少清理归属依据") from exc
        if plan[:len(progress)] != progress:
            raise ValueError("清理进度与批准范围不符")
        steps = _steps(root, resources, by_source, basis["version"], progress)
        locks.callback(steps.close)
        while True:
            try:
                action = next(steps, None)
            except (ValueError, OSError, RuntimeError) as exc:
                _record(basis, "failed", ["已归档待清理"], f"已归档待清理，{exc}")
                raise
            if action is None:
                if plan != progress:
                    raise ValueError("清理进度未闭合")
                return dict(state="cleaned")
            _record(basis, "progress", action, "已核实清理结果")
            progress.append(action)
