"""七技能批次保护。调用方持有写锁，显式登记完整技能目录和所有额外技能副本。

guard = NativeGuard(Path.home() / ".agents/skills", Path("agent/skills/grilling"))
before = guard.snapshot()
guard.preflight(before, writes=[output], installs=[(source, destination)])
# 仅执行已检查的操作，异常时也在 finally 中核对
guard.verify(before)

安装计划须展开实际源和落点（含删除与链接）。不代替互斥或系统写入拦截。
"""

import hashlib
import os
import stat
from pathlib import Path
from typing import NamedTuple

NAMES = ("grilling", "to-spec", "to-tickets", "implement-spec", "implement", "tdd", "code-review")


class GuardError(RuntimeError):
    """停止写入，保留原件和差异。"""


class Entry(NamedTuple):
    device: int
    inode: int
    mode: int
    mtime_ns: int
    target: str
    sha256: str


class NativeGuard:
    def __init__(self, skills: Path, *copies: Path):
        self.roots = [p.absolute() for p in [*(skills / n for n in NAMES), *copies]]

    def snapshot(self) -> dict[str, Entry]:
        entries = {}

        def visit(path, ancestors):
            info = path.lstat()
            identity = (info.st_dev, info.st_ino)
            if identity in ancestors:
                raise GuardError(f"Link cycle: {path}")
            mode = info.st_mode
            target = digest = ""
            if stat.S_ISLNK(mode):
                target = os.readlink(path)
                visit(path.parent / target, ancestors | {identity})
            elif stat.S_ISDIR(mode):
                for child in path.iterdir():
                    visit(child, ancestors | {identity})
            elif stat.S_ISREG(mode):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                raise GuardError(f"Unsupported file: {path}")
            entries[str(path)] = Entry(info.st_dev, info.st_ino, mode, info.st_mtime_ns,
                                       target, digest)

        try:
            for root in self.roots:
                if not (root / "SKILL.md").is_file():
                    raise GuardError(f"Missing SKILL.md: {root}")
                visit(root, set())
        except OSError as exc:
            raise GuardError(str(exc)) from exc
        return entries

    def verify(self, before: dict[str, Entry]) -> None:
        after = self.snapshot()
        changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
        if changed:
            raise GuardError(f"Native skill drift: {changed}")

    def preflight(self, before, *, writes=(), installs=()) -> None:
        """每次写前核对基线。安装项为 (源, 目标)，拒绝派生及新原生入口。"""
        self.verify(before)
        identities = {(e.device, e.inode) for e in before.values()}
        protected = {Path(p).resolve(strict=True) for p in before}
        parents = {parent for p in protected | set(self.roots) for parent in p.parents}

        def check(path, install=False):
            path = Path(path).absolute()
            real = path.resolve()
            if path in parents or real in parents:
                raise GuardError(f"Protected ancestor: {path}")
            if install and any(n in p.parts for n in NAMES for p in (path, real)):
                raise GuardError(f"Native install: {path}")
            for item in (real, *real.parents):
                try:
                    info = item.stat()
                except FileNotFoundError:
                    continue
                if (info.st_dev, info.st_ino) in identities:
                    raise GuardError(f"Protected target: {path}")

        for path in writes:
            check(path)
        for source, destination in installs:
            check(source)
            check(destination, install=True)
