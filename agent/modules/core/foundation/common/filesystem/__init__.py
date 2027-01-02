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


def _write(parent, name, content, mode, *, preserve=False):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(content)
            out.flush()
            os.fchmod(out.fileno(), mode & 0o777)
            os.fsync(out.fileno())
            if preserve:
                return os.fstat(out.fileno())
    except BaseException:
        if not preserve:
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


def _move(fd, source, target, *, swap, guard=None):
    import ctypes
    import sys

    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        move = getattr(libc, "renameatx_np", None)
        flags = 2 if swap else 4  # RENAME_SWAP / RENAME_EXCL
    elif sys.platform == "linux":
        move = getattr(libc, "renameat2", None)
        flags = 2 if swap else 1  # RENAME_EXCHANGE / RENAME_NOREPLACE
    else:
        move = None
    if move is None:
        raise NotImplementedError("atomic publication unavailable")
    args = fd, os.fsencode(source), fd, os.fsencode(target), flags
    # Native exchange cannot condition the swap on inode identity.
    if guard is not None:
        guard()
    if move(*args):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), target)


class _Lock:
    def __init__(self, fd):
        self.fd = fd


@contextmanager
def directory_lock(directory):
    """Acquire a nonblocking directory lock. Pass the token as lock=."""
    import fcntl

    if not os.fspath(directory):
        raise Conflict("empty directory")
    with _parent(Path(directory), ".lock") as (fd, _):
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        token = _Lock(fd)
        try:
            yield token
        finally:
            token.fd = None


@contextmanager
def _locked(root, relative, lock):
    if not os.fspath(root):
        raise Conflict("empty root")
    with _parent(Path(root), relative) as (fd, name):
        if lock is None:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif (not isinstance(lock, _Lock) or lock.fd is None
              or _directory_identity(lock.fd) != _directory_identity(fd)):
            raise Conflict("inactive or unrelated directory lock")
        yield fd, name


def create_exclusive(root, relative, content, *, lock=None):
    """Publish complete bytes without replacing any existing entry."""
    return _publish(root, relative, None, content, lock)


def exchange(root, relative, expected, content, *, lock=None):
    """Atomically swap and verify both entries under the parent lock."""
    if not isinstance(expected, Identity):
        raise TypeError("expected Identity")
    return _publish(root, relative, expected, content, lock)


class RecoveryRequired(Unverified):
    """Publication cannot be verified. Inspect both paths before retrying."""

    def __init__(self, target, recovery):
        self.recovery = recovery
        super().__init__(f"publication uncertain: inspect {target} and {recovery}")


class Restored(Conflict):
    """The displaced file was restored. The candidate remains at recovery."""

    def __init__(self, target, recovery):
        self.recovery = recovery
        super().__init__(f"restored {target}, candidate at {recovery}")


def _publish(root, relative, expected, content, lock):
    if not isinstance(content, bytes):
        raise TypeError("expected bytes")
    with _locked(root, relative, lock) as (fd, name):
        def inspect(leaf):
            path = Path(relative).with_name(leaf)
            identity, _ = read_identity(root, path)
            with _parent(Path(root), path) as (current, _):
                if _directory_identity(current) != _directory_identity(fd):
                    raise Conflict("parent changed")
            return identity

        def check(leaf, wanted):
            if inspect(leaf) != wanted:
                raise Conflict(leaf)

        def discard(wanted, *, published=None):
            # Never unlink a public recovery name. Recheck what actually moved
            # inside a private directory pinned by fd before removing it.
            nonlocal recovery
            stage = ".discard-" + secrets.token_hex(16)
            os.mkdir(stage, 0o700, dir_fd=fd)
            private = os.open(stage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                              dir_fd=fd)
            try:
                directory = os.fstat(private)
                if directory.st_uid != os.geteuid() or directory.st_mode & 0o077:
                    raise Conflict(stage)
                entry = secrets.token_hex(16)
                os.rename(temp, entry, src_dir_fd=fd, dst_dir_fd=private)
                recovery = target.parent / stage / entry
                state = _lookup(private, entry)
                if state is None:
                    raise Conflict(stage)
                base, _, info = _read(private, entry, expected_state=state)
                if Identity(info.st_dev, info.st_ino, *base) != wanted:
                    raise Conflict(stage)
                if published is not None:
                    live = _lookup(fd, name)
                    if live is None:
                        raise Conflict(name)
                    check(name, published)
                if not os.path.samestat(directory, os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                    raise Conflict(stage)
                if _lookup(private, entry) != state:
                    raise Conflict(entry)
                if published is not None and _lookup(fd, name) != live:
                    raise Conflict(name)
                # These checks and unlink are separate syscalls. Only cooperating
                # writers are excluded between each final stat and unlink.
                os.unlink(entry, dir_fd=private)
                current = os.stat(stage, dir_fd=fd, follow_symlinks=False)
                if not os.path.samestat(directory, current):
                    raise Conflict(stage)
                os.rmdir(stage, dir_fd=fd)
            finally:
                os.close(private)

        swap = expected is not None
        mode = 0o600
        if "\0" in name:
            raise ValueError("embedded null byte")
        if swap:
            initial = _lookup(fd, name)
            if initial is None:
                raise Conflict(name)
            check(name, expected)
            mode = initial.mode
        temp = ".publish-" + secrets.token_hex(16)
        target = Path(root) / relative
        recovery = target.with_name(temp)
        try:
            info = _write(fd, temp, content, mode, preserve=True)
        except OSError as error:
            raise RecoveryRequired(target, recovery) from error
        candidate = Identity(info.st_dev, info.st_ino, info.st_mtime_ns,
                             hashlib.sha256(content).hexdigest())
        try:
            check(temp, candidate)
            if swap:
                check(name, expected)
                if _lookup(fd, name) != initial:
                    raise Conflict(name)
            _move(fd, temp, name, swap=swap)
        except (OSError, Conflict, NotImplementedError):
            try:
                check(temp, candidate)
                discard(candidate)
            except Exception as error:
                raise RecoveryRequired(target, recovery) from error
            raise
        try:
            check(name, candidate)
            if not swap:
                return candidate
            displaced = inspect(temp)
            if displaced == expected:
                check(name, candidate)
                check(temp, expected)
                discard(expected, published=candidate)
                return candidate

            # An unrelated inode at the recovery path is not proof of origin.
            if (displaced.device, displaced.inode) != (expected.device, expected.inode):
                raise Conflict(temp)

            def guard_restore():
                check(temp, displaced)
                check(name, candidate)

            _move(fd, temp, name, swap=True, guard=guard_restore)
            check(name, displaced)
            check(temp, candidate)
        except Exception as error:
            raise RecoveryRequired(target, recovery) from error
        raise Restored(target, recovery)
