"""Independent receipts on the coordinator's evidence root, outside task trees."""
from contextlib import contextmanager
from dataclasses import dataclass
import ctypes
import hashlib
import json
import os
import stat
import sys
from uuid import uuid4


@contextmanager
def directory(name, parent=None):
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def attribute(fd, task, value=None):
    """Read, replace, or remove (empty bytes) one task's receipt vector."""
    key = b"user.sdd." + hashlib.sha256(task.encode()).hexdigest().encode()
    if sys.platform != "darwin":
        if not hasattr(os, "getxattr"):
            raise ValueError("文件系统缺少扩展属性支持")
        if value is None:
            return os.getxattr(fd, key)
        if value:
            return os.setxattr(fd, key, value)
        return os.removexattr(fd, key)

    # Darwin has extra position/options arguments and no Python os.*xattr.
    libc = ctypes.CDLL(None, use_errno=True)
    if value is None:
        buffer = ctypes.create_string_buffer(65536)
        size = libc.fgetxattr(fd, key, buffer, len(buffer), 0, 0)
        if size >= 0:
            return buffer.raw[:size]
    elif value:
        if not libc.fsetxattr(fd, key, value, len(value), 0, 0):
            return
    elif not libc.fremovexattr(fd, key, 0):
        return
    error = ctypes.get_errno()
    raise OSError(error, os.strerror(error), task)


def identity(folder, info):
    return hashlib.sha256(os.fsencode(folder) + f":{info.st_dev}:{info.st_ino}".encode()).digest()


def fingerprint(path, info, content):
    fields = [path.name, info.st_dev, info.st_ino, info.st_mtime_ns]
    return hashlib.sha256(json.dumps(fields).encode() + content).digest()


@dataclass(frozen=True)
class State:
    vector: bytes
    gap: bytes = b""
    writing: bytes = b""
    nonce: bytes = b""
    creating: bool = False
    retry: bool = False
    removing: bool = False

    @property
    def receipts(self):
        return [self.vector[i:i+32] for i in range(32, len(self.vector), 32)]


def state(parent, folder, fd):
    """Decode committed, writing, prepared, cleaning and final removal receipts."""
    raw = attribute(parent, folder.name)
    marker = raw[-1:] if len(raw) % 32 == 1 else None
    if marker == b"+" and len(raw) >= 97:
        result = State(raw[:-65], gap=raw[-33:-1], nonce=raw[-65:-33], creating=True)
    elif marker == b"w" and len(raw) >= 161:
        result = State(raw[:-129], gap=raw[-33:-1], writing=raw[-97:-33], nonce=raw[-129:-97])
    elif marker == b"p" and len(raw) >= 129:
        result = State(raw[:-65], gap=raw[-33:-1], nonce=raw[-65:-33])
    elif marker == b"~" and len(raw) >= 129:
        result = State(raw[:-97], gap=raw[-33:-1], writing=raw[-97:-33])
    elif marker == b"?" and len(raw) >= 97:
        result = State(raw[:-33], gap=raw[-33:-1])
    elif marker == b"!":
        result = State(raw[:-1], retry=True)
    elif marker == b"-" and raw[-33:-1] == identity(folder, os.fstat(parent)):
        result = State(raw[:-33], retry=True, removing=True)
    else:
        result = State(raw)
    vector = result.vector
    if (len(vector) < (32 if result.writing or result.creating else 64) or len(vector) % 32
            or (fd is None and not result.removing)
            or (fd is not None and vector[:32] != identity(folder, os.fstat(fd)))):
        raise ValueError(f"任务归属不符: {folder}")
    return result


def retire_partial(parent, temp, path, writing, content):
    # Before write returns there is no mtime receipt. Require the original
    # inode and an exact prefix of the originally intended bytes.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(temp, flags, dir_fd=parent), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or writing != identity(path, info) + hashlib.sha256(content).digest()
                or stream.read(len(content) + 1) != content[:info.st_size]
                or info.st_size > len(content)):
            raise ValueError(f"未知临时记录: {temp}")
        receipt = fingerprint(path, info, content[:info.st_size])
        verified(parent, path, receipt, source=temp, remove=True)


def verified(fd, path, receipt, *, remove=False, source=None):
    name = source or path.name
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
        if remove:
            # os.unlink would dispatch os.remove *after* our last check.
            unlink = ctypes.CDLL(None, use_errno=True).unlinkat
            encoded = os.fsencode(name)
            sys.audit("os.remove", name, fd)
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"unsafe file: {path}")
        content = stream.read()
        if fingerprint(path, info, content) != receipt:
            raise ValueError(f"receipt mismatch: {path}")
        if remove:
            # POSIX unlinkat has no inode predicate. A hostile same-UID writer
            # can still race stat -> unlinkat inside this private directory.
            entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not os.path.samestat(info, entry) or entry.st_nlink != 1:
                raise ValueError(f"replaced file: {path}")
            if unlink(fd, encoded, 0):
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error), path.name)
            return
        return content.decode()


def move_exclusive(source, target, name, destination=None, *, opened=None):
    # A competing writer may have recreated the original name. Never overwrite it.
    libc = ctypes.CDLL(None, use_errno=True)
    api, flag = ("renameatx_np", 4) if sys.platform == "darwin" else ("renameat2", 1)
    rename = getattr(libc, api, None)
    if rename is None:
        raise ValueError("系统不支持排他恢复")
    destination = destination or name
    sys.audit("os.rename", name, destination, source, target)
    if opened is not None:
        entry = os.stat(name, dir_fd=source, follow_symlinks=False)
        if not os.path.samestat(entry, os.fstat(opened)) or entry.st_nlink != 1:
            raise ValueError(f"发布源被替换: {name}")
    if rename(source, os.fsencode(name), target, os.fsencode(destination), flag):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), name)


def recover(fd, folder, private, paths, receipts):
    """Restore only the last missing prefix entry, without clobbering a name."""
    with directory(private, fd) as isolated:
        location = folder / private
        if attribute(isolated, folder.name) != identity(location, os.fstat(isolated)):
            raise ValueError(f"未知隔离目录: {location}")
        names = os.listdir(isolated)
        if names:
            public = set(os.listdir(fd))
            missing = [i for i, path in enumerate(paths) if path.name not in public]
            if not missing or missing != list(range(len(missing))):
                raise ValueError(f"隔离记录冲突: {location}")
            i = missing[-1]
            path = paths[i]
            if names != [path.name]:
                raise ValueError(f"未知隔离内容: {location}")
            verified(isolated, path, receipts[i])
            move_exclusive(isolated, fd, path.name)
        if not os.path.samestat(os.fstat(isolated), os.stat(private, dir_fd=fd, follow_symlinks=False)):
            raise ValueError(f"隔离目录被替换: {location}")
        remove_directory(fd, private, isolated)


def remove_directory(parent, name, fd):
    # Like verified(), check the open identity after all pre-removal hooks.
    unlink = ctypes.CDLL(None, use_errno=True).unlinkat
    encoded = os.fsencode(name)
    flag = 0x80 if sys.platform == "darwin" else 0x200  # AT_REMOVEDIR
    sys.audit("os.rmdir", name, parent)
    if not os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False)):
        raise ValueError(f"目录被替换: {name}")
    if unlink(parent, encoded, flag):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), name)
    sys.audit("sdd.directory_removed", name)


def retire_directory(parent, folder, state, fd=None, *, remaining):
    """Detach the public name before removing the verified empty directory."""
    name = folder.name
    retired = ".retired-" + hashlib.sha256(state.vector).hexdigest()
    if fd is not None:
        sys.audit("os.rmdir", name, parent)
        if not os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False)):
            raise ValueError(f"目录被替换: {folder}")
        move_exclusive(parent, parent, name, retired)
    remaining.append(folder.with_name(retired))
    if retired in os.listdir(parent):
        with directory(retired, parent) as detached:
            if identity(folder, os.fstat(detached)) != state.vector[:32]:
                move_exclusive(parent, parent, retired, name)
                remaining.pop()
                raise ValueError(f"隔离时目录被替换: {folder}")
            remove_directory(parent, retired, detached)
    remaining.pop()
    if name in os.listdir(parent):
        raise ValueError(f"保留重建的任务目录: {folder}")
    sys.audit("sdd.directory_removed", name, parent)


def discard(fd, pending, receipt):
    """Track custody so failures report the surviving names, including isolation."""
    path = pending[0]
    private = ".cleanup-" + uuid4().hex
    os.mkdir(private, 0o700, dir_fd=fd)
    pending.append(path.parent / private)
    with directory(private, fd) as isolated:
        try:
            attribute(isolated, path.parent.name, identity(path.parent / private, os.fstat(isolated)))
            move_exclusive(fd, isolated, path.name)
            pending.pop(0)
            try:
                verified(isolated, path, receipt, remove=True)
            except (OSError, ValueError):
                move_exclusive(isolated, fd, path.name)
                pending.insert(0, path)
                raise
        finally:
            try:
                remove_directory(fd, private, isolated)
                pending.pop()
            except OSError as exc:
                raise ValueError(f"检查隔离现场 {path.parent / private}") from exc
