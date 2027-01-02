"""Coordinator-only cleanup under the original delivery receipt."""
from argparse import Namespace
from contextlib import ExitStack, contextmanager
import json
import os
import subprocess
from pathlib import Path

from .archive import _batch_receipt, _check_batch, cleanup_recheck, materials, move_exclusive
from .evidence_core import stage
from .recovery.baseline import checkout, git
from .workspace import digest, locked, read_record, snapshot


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


def _check_open_files(tree):
    # The caller holds a read-only directory lock. Use it to check that
    # lsof actually sees this process, including on a partially visible host.
    result = subprocess.run(["lsof", "-nP", "-Ffa", "+D", tree], capture_output=True)
    fields = result.stdout.splitlines()
    if (result.returncode not in (0, 1) or result.stderr
            or f"p{os.getpid()}".encode() not in fields):
        raise ValueError(f"无法核实写句柄 {tree}")
    if any(field.startswith(b"a") and field != b"ar" for field in fields):
        raise ValueError(f"隔离树存在写句柄或访问模式不明 {tree}")


def _isolation(item):
    key = digest(json.dumps([item["tree"], item["identity"]], sort_keys=True).encode())
    return Path(item["tree"]).parent / (".sdd-cleanup-" + key)


def _remove_tree(root, item, row, version):
    tree = Path(item["tree"])
    files = {Path(name) for name in git(tree, "ls-files", "-z").split("\0") if name}
    files.add(Path(".git"))
    directories = {parent for name in files for parent in name.parents}
    before = materials(tree)
    if set(before) != files | directories or any(not isinstance(before[p], tuple) for p in files):
        raise ValueError(f"隔离树有未知材料 {tree}")

    # Never let Git recursively remove a live worktree. Move its registration
    # away from the public path, then retire only the files we checked.
    private = _isolation(item)
    private.mkdir(mode=0o700)
    isolated = private / "checkout"
    try:
        git(root, "worktree", "move", "--", str(tree), str(isolated))
        _verify_tree(root, dict(item, tree=str(isolated)), row, version, marker=False)
        # Git rewrites the checkout pointer on move, even for an absolute gitdir.
        pointer = Path(".git")
        moved = materials(isolated)
        if isinstance(moved.get(pointer), tuple) and moved[pointer][::2] == before[pointer][::2]:
            before[pointer] = moved[pointer]
        if os.path.lexists(tree) or moved != before:
            raise ValueError(f"隔离后工作树变化 {isolated}")
        _check_open_files(isolated)
        slot = private / "retiring"
        for name in sorted(files, key=lambda path: (path == pointer, path)):
            if name == pointer and set(materials(isolated)) != directories | {pointer}:
                raise ValueError(f"隔离树新增材料 {isolated}")
            move_exclusive(isolated / name, slot)
            if not slot.is_file() or snapshot(slot) != before[name]:
                raise ValueError(f"隔离文件变化 {slot}")
            slot.unlink()
        for name in sorted(directories, key=lambda path: -len(path.parts)):
            (isolated / name).rmdir()
        private.rmdir()
        # Block recreation of the registered child while Git drops its
        # administrative entry. Any unexpected path makes exclusive create fail.
        private.touch(mode=0o600, exist_ok=False)
        guard = snapshot(private)
        if (os.path.lexists(tree) or "worktree " + str(isolated) not in _registration(root)
                or snapshot(private) != guard):
            raise ValueError(f"隔离树登记变化 {isolated}")
        git(root, "worktree", "remove", "--", str(isolated))
        if snapshot(private) != guard:
            raise ValueError(f"隔离路径变化 {private}")
        private.unlink()
    except (ValueError, OSError) as exc:
        raise ValueError(f"隔离清理暂停，核实 {tree} 和 {private}：{exc}") from exc


def _registration(root):
    return git(root, "worktree", "list", "--porcelain", "-z").split("\0")


def _tree_gone(root, item):
    tree = Path(item["tree"])
    registration = _registration(root)
    private = _isolation(item)
    if os.path.lexists(private):
        isolated = private / "checkout"
        verified = (private.resolve() == private and isolated.resolve() == isolated
                    and "worktree " + str(isolated) in registration and isolated.is_dir()
                    and isolated.stat().st_ino == item["identity"]["inode"]
                    and (isolated / ".git").is_file() and checkout(isolated) == item["identity"])
        state = "隔离身份已核实" if verified else "隔离身份待核实"
        raise ValueError(f"{state}，须人工核对 {tree} → {isolated} 及 {private / 'retiring'}")
    registered = "worktree " + str(tree) in registration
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


@contextmanager
def _prepared(root, operation):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SDD_", "GIT_"))}
    with subprocess.Popen(["git", "-C", root, "update-ref", "--no-deref", "--stdin"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env) as proc:
        try:
            proc.stdin.write(os.fsencode(f"start\n{operation}\nprepare\n"))
            proc.stdin.flush()
            if proc.stdout.readline() != b"start: ok\n" or proc.stdout.readline() != b"prepare: ok\n":
                raise ValueError(f"引用事务准备失败 {root} {operation}")
            yield proc
        finally:
            # EOF without commit aborts a prepared transaction.
            if proc.poll() is None:
                proc.stdin.close()
                proc.wait()


def _delete_branch(root, item, version):
    """Hold every registered HEAD lock until the ref deletion has committed."""
    ref = "refs/heads/" + item["identity"]["branch"]
    _check_ref(root, item, version)
    registered = _registration(root)
    with ExitStack() as locks:
        # Git rejects worktrees/<id>/HEAD in update-ref --stdin. Prepare a
        # verify-only transaction from each checkout and keep its pipe open.
        for entry in registered:
            if entry.startswith("worktree "):
                path = Path(entry.removeprefix("worktree "))
                if (git(path, "rev-parse", "--show-toplevel") != str(path)
                        or git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
                        != item["identity"]["common"]):
                    raise ValueError(f"工作树归属不符 {path}")
                oid = git(path, "rev-parse", "--verify", "HEAD")
                locks.enter_context(_prepared(path, f"verify HEAD {oid}"))
        proc = locks.enter_context(_prepared(root, f"delete {ref} {item['head']}"))
        _check_ref(root, item, version)
        if (not _tree_gone(root, item) or _branch_gone(root, item)
                or registered != _registration(root)):
            raise ValueError(f"分支或工作树变化 {ref}")
        output, error = proc.communicate(b"commit\n")
        if proc.returncode or output != b"commit: ok\n":
            raise ValueError(f"分支事务失败 {ref} {os.fsdecode(error)}")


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


def verify_candidate(root, version, resources):
    if resources or os.path.lexists(root / ".git"):
        if git(root, "rev-parse", "--verify", "HEAD") != version:
            raise ValueError("交付版本变化")


def _steps(root, resources, rows, version, progress):
    verify_candidate(root, version, resources)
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
            _check_open_files(tree)
            if item["writer"] is not None:
                saved = tree / ".sdd-writer.released"
                if os.path.lexists(saved):
                    if checkout(tree) != item["identity"]:
                        raise ValueError(f"隔离树归属不符 {tree}")
                    _released(saved, item["writer"])
                    if os.path.lexists(writer):
                        raise ValueError(f"释放标记重建 {writer}")
                    if marker not in progress:
                        move_exclusive(saved, writer)
                if marker not in progress:
                    _verify_tree(root, item, row, version, marker=True)
                    move_exclusive(writer, saved)
                    _released(saved, item["writer"])
                    yield marker
                if os.path.lexists(saved):
                    _released(saved, item["writer"])
                    saved.unlink()
            _verify_tree(root, item, row, version, marker=False)
            _remove_tree(root, item, row, version)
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
            _delete_branch(root, item, version)
            if not _branch_gone(root, item):
                raise ValueError(f"分支未移除 {branch}")
        if removed not in progress:
            yield removed


def cleanup_checklist():
    """Revalidate every archived item before processing the approved local resources."""
    root = Path.cwd()
    with ExitStack() as locks:
        context, rows, done, basis, progress = _batch_receipt(locks)
        if done != len(rows):
            raise ValueError("全批归档尚未完成")
        try:
            _check_batch(None, locks, context, rows, done)
        except (ValueError, OSError, RuntimeError) as exc:
            _record(basis, "failed", ["已归档待清理"], f"已归档待清理，{exc}")
            raise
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
                # With no remaining operations there is no new action receipt
                # to supersede a lock failure. Preserve it and identify its retry.
                folder = root / ".sdd" / "evidence" / basis["task"]
                history, gap = stage.read_records(folder)
                if gap:
                    raise ValueError("清理记录未核实")
                last = next(r for r in reversed(history) if r["stage"] == "delivery")
                retry = cleanup_recheck(last)
                if retry:
                    _record(basis, "progress", retry, "已重新核实全批归档及清理结果")
                return dict(state="cleaned")
            _record(basis, "progress", action, "已核实清理结果")
            progress.append(action)
