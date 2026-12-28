"""POSIX single-volume file batches. The existing root is the lock domain.

Changes are ordered relative names -> File, Link or None (unlink).
Pass the preview snapshot, including any read-only guards, to commit.
Interrupted activation leaves a journal for explicit, repeatable recovery.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile

from . import Conflict, read_snapshot

_PENDING = ".filesystem-transaction"


@dataclass(frozen=True)
class File:
    data: bytes
    mode: int = 0o644


@dataclass(frozen=True)
class Link:
    target: str


def checked(root, name):
    rel = Path(name)
    if (not rel.parts or rel.is_absolute() or ".." in rel.parts
            or str(rel) != name or rel.parts[0] == _PENDING):
        raise ValueError(f"unsafe path: {name}")
    path = Path(root) / rel
    for parent in path.parents:
        if parent.is_symlink():
            raise Conflict(str(parent))
        if parent == root:
            break
    return path


def _state(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode):
        return dict(target=os.readlink(path), mtime_ns=info.st_mtime_ns)
    if not stat.S_ISREG(info.st_mode):
        raise Conflict(str(path))
    stamp, _ = read_snapshot(path.parent, path.name)
    return dict(sha256=stamp.digest, mode=stat.S_IMODE(info.st_mode), mtime_ns=stamp.mtime_ns)


def snapshot(root, names):
    return {name: _state(checked(Path(root), name)) for name in names}


@contextmanager
def exclusive(root):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _verify(path, expected):
    if _state(path) != expected:
        raise Conflict(f"文件或链接已变化，请重新计算计划: {path}")


def _stage(path, value):
    if isinstance(value, Link):
        path.symlink_to(value.target)
    elif isinstance(value, File):
        with path.open("xb") as stream:
            stream.write(value.data)
            os.fchmod(stream.fileno(), value.mode)
            stream.flush()
            os.fsync(stream.fileno())
        if _state(path)["sha256"] != sha256(value.data).hexdigest():
            raise Conflict(str(path))
    elif value is not None:
        raise TypeError("expected File, Link or None")
    return _state(path)


def _discard(journal):
    # Rename before cleanup so interruption cannot expose a half-deleted journal.
    with tempfile.TemporaryDirectory(dir=journal.parent) as temp:
        journal.rename(Path(temp) / "done")


def _restore(root, journal, checkpoint):
    if journal.is_symlink() or not journal.is_dir():
        raise Conflict(str(journal))
    record = json.loads((journal / "batch").read_bytes())
    rows = record["rows"]
    # Check the entire batch before touching any target, including during retries.
    expected = set(record["dirs"]) | {name for name, _, _ in rows}
    for name in record["dirs"]:
        directory = checked(root, name)
        try:
            mode = directory.lstat().st_mode
        except FileNotFoundError:
            continue  # Not created yet, or already removed on a prior attempt.
        if not stat.S_ISDIR(mode):
            raise Conflict(f"待清理目录已变化: {directory}")
        for child in directory.iterdir():
            if str(child.relative_to(root)) not in expected:
                raise Conflict(f"待清理目录含未知内容: {child}")

    todo = []
    for index, (name, before, after) in enumerate(rows):
        path = checked(root, name)
        # Atomic renames double as progress markers. An absent newly installed
        # file alone is not evidence that rollback already ran.
        staged = journal / f"new-{index}"
        backup = journal / f"old-{index}"
        if after is None:
            backup = journal / f"removed-{index}"
            applied = os.path.lexists(backup)
        else:
            applied = not os.path.lexists(staged) and (
                before is None or os.path.lexists(backup))
        if not applied:
            _verify(path, before)
            continue
        _verify(path, after)
        if before is not None:
            _verify(backup, before)
        todo.append((name, path, backup if before else staged, before, after))
    for name, path, backup, before, after in reversed(todo):
        _verify(checked(root, name), after)
        if before is None:
            path.replace(backup)
        else:
            backup.replace(path)
        _verify(path, before)
        if checkpoint:
            checkpoint(name)
    for name in sorted(record["dirs"], key=lambda n: len(Path(n).parts), reverse=True):
        try:
            checked(root, name).rmdir()
        except FileNotFoundError:
            pass
    _discard(journal)


def pending(root):
    return os.path.lexists(Path(root) / _PENDING)


def recover(root, *, checkpoint=None):
    root = Path(root)
    with exclusive(root):
        journal = root / _PENDING
        if not os.path.lexists(journal):
            return False
        _restore(root, journal, checkpoint)
        return True


def commit(root, changes, baseline, *, validate=None, verify=None, checkpoint=None):
    """Revalidate approval under the lock. Ordinary failures roll back immediately."""
    root = Path(root)
    journal = root / _PENDING
    with exclusive(root):
        if pending(root):
            raise Conflict("有未完成事务，请先恢复")
        if snapshot(root, baseline) != baseline:
            raise Conflict("基线变化，请重新计算计划")
        if validate:
            validate()
        if not changes:
            return
        rows, dirs = [], set()
        with tempfile.TemporaryDirectory(dir=root) as temp:
            stage = Path(temp) / "stage"
            stage.mkdir()
            for index, (name, value) in enumerate(changes.items()):
                path = checked(root, name)
                before = baseline[name]
                if before is not None and value is not None:
                    backup = stage / f"old-{index}"
                    shutil.copy2(path, backup, follow_symlinks=False)
                    _verify(backup, before)
                for parent in path.parents:
                    if parent == root or parent.exists():
                        break
                    dirs.add(str(parent.relative_to(root)))
                rows.append((name, before, _stage(stage / f"new-{index}", value)))
            with (stage / "batch").open("x") as stream:
                json.dump(dict(rows=rows, dirs=sorted(dirs)), stream)
                stream.flush()
                os.fsync(stream.fileno())
            stage.rename(journal)
        try:
            expected = baseline.copy()
            for index, (name, before, after) in enumerate(rows):
                path = checked(root, name)
                _verify(path, before)
                if after is None:
                    if before is not None:
                        path.replace(journal / f"removed-{index}")
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    (journal / f"new-{index}").replace(path)
                expected[name] = after
                _verify(path, after)
                if checkpoint:
                    checkpoint(name)
            if verify:
                verify()
            if snapshot(root, expected) != expected:
                raise Conflict("写后复核失败")
        except Exception:
            _restore(root, journal, None)
            raise
        _discard(journal)
