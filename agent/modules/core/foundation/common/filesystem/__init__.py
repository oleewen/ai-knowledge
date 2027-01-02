"""Rooted byte snapshots and conditional replacement for cooperating local writers."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import secrets
import stat
from typing import NamedTuple


class Snapshot(NamedTuple):
    mtime_ns: int
    digest: str


class Conflict(RuntimeError):
    """The file does not match its expected state."""


class Unverified(RuntimeError):
    """Replacement completed but the installed bytes could not be verified."""


@contextmanager
def _parent(root, relative, *, lock=False):
    if os.name != "posix":
        raise NotImplementedError("requires POSIX dir_fd and flock")
    import fcntl

    path = Path(relative)
    if path.is_absolute() or not path.name or ".." in path.parts:
        raise ValueError(f"invalid relative path: {relative}")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in path.parts[:-1]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        if lock:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd, path.name
    finally:
        os.close(fd)


def _read(parent, name, *, expected_state=None):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=parent), "rb") as stream:
        start = os.fstat(stream.fileno())
        if expected_state is not None and _file_state(start) != expected_state:
            raise Conflict(name)
        if not stat.S_ISREG(start.st_mode):
            raise ValueError("expected a regular file")
        content = stream.read()
        if expected_state is not None and _file_state(os.fstat(stream.fileno())) != expected_state:
            raise Conflict(name)
        end = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if expected_state is not None and _file_state(end) != expected_state:
            raise Conflict(name)
        if (not os.path.samestat(start, end) or start.st_mtime_ns != end.st_mtime_ns
                or start.st_ctime_ns != end.st_ctime_ns or end.st_size != len(content)):
            raise Conflict(name)
    return Snapshot(end.st_mtime_ns, hashlib.sha256(content).hexdigest()), content, end


class Identity(NamedTuple):
    device: int
    inode: int
    mtime_ns: int
    digest: str


class _FileState(NamedTuple):
    mode: int
    device: int
    inode: int
    mtime_ns: int
    size: int
    ctime_ns: int


def _file_state(info):
    try:
        state = _FileState(info.st_mode, info.st_dev, info.st_ino, info.st_mtime_ns,
                           info.st_size, info.st_ctime_ns)
    except AttributeError as error:
        raise Conflict("incomplete file metadata") from error
    if None in state or not stat.S_ISREG(state.mode):
        raise Conflict("incomplete or non-regular file")
    return state


def _lookup(parent, name):
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return _file_state(info)


def _directory_identity(fd):
    info = os.fstat(fd)
    mode = getattr(info, "st_mode", None)
    device = getattr(info, "st_dev", None)
    inode = getattr(info, "st_ino", None)
    if None in (mode, device, inode) or not stat.S_ISDIR(mode):
        raise Conflict("incomplete or non-directory parent")
    return device, inode


def read_identity(root, relative):
    """Return a stable identity and bytes. Only an absent leaf signals missing."""
    # Strip trailing separators and "." without resolving trusted ancestors.
    root = os.fspath(root)
    if not root:
        raise Conflict("empty root")
    root = Path(os.fsdecode(root))
    try:
        with _parent(root, relative) as (parent, name):
            initial = _lookup(parent, name)
            if initial is not None:
                base, content, info = _read(parent, name, expected_state=initial)
            # A pinned directory may have been moved out of the rooted path.
            with _parent(root, relative) as (current, leaf):
                if _directory_identity(parent) != _directory_identity(current):
                    raise Conflict(name)
                if _lookup(current, leaf) != initial:
                    raise Conflict(name)
            if initial is not None:
                return Identity(info.st_dev, info.st_ino, *base), content
    except OSError as error:
        raise Conflict(relative) from error
    raise FileNotFoundError(relative)


def read_snapshot(root, relative):
    """Return a baseline and its bytes from one checked descriptor."""
    with _parent(root, relative) as location:
        return _read(*location)[:2]


def snapshot(root, relative):
    with _parent(root, relative) as location:
        return _read(*location)[0]


def _write(parent, name, content, mode):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(content)
            out.flush()
            os.fchmod(out.fileno(), mode & 0o777)
            os.fsync(out.fileno())
    except BaseException:
        os.unlink(name, dir_fd=parent)
        raise


def backup(root, relative, destination):
    """Save a stable snapshot to a new file, never overwriting another backup."""
    with _parent(root, relative) as location:
        state, content, _ = _read(*location)
    with _parent(root, destination) as location:
        _write(*location, content, 0o600)
    return state


def replace(root, relative, expected, content):
    if not isinstance(content, bytes):
        raise TypeError("expected bytes")
    digest = hashlib.sha256(content).hexdigest()
    with _parent(root, relative, lock=True) as (parent, name):
        try:
            current, _, original = _read(parent, name)
        except FileNotFoundError as error:
            raise Conflict(name) from error
        if current != expected:
            raise Conflict(name)
        temp = ".replace-" + secrets.token_hex(16)
        _write(parent, temp, content, original.st_mode)
        try:
            try:
                latest = os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError as error:
                raise Conflict(name) from error
            if not os.path.samestat(original, latest) or original.st_ctime_ns != latest.st_ctime_ns:
                raise Conflict(name)
            os.replace(temp, name, src_dir_fd=parent, dst_dir_fd=parent)
        except BaseException:
            os.unlink(temp, dir_fd=parent)
            raise
        try:
            actual, _, _ = _read(parent, name)
        except (OSError, Conflict, ValueError) as error:
            raise Unverified(name) from error
        if actual.digest != digest:
            raise Unverified(name)
        return actual
