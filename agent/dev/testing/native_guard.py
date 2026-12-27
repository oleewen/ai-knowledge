"""七技能批次保护。调用方持有写锁，显式登记完整技能目录和所有额外技能副本。

guard = NativeGuard(Path.home() / ".agents/skills", Path("agent/skills/grilling"))
before = guard.snapshot()
guard.execute(before, writes=[(output, b"data")], installs=[(source, destination)])

仅复制普通文件内容。整批预检后依次写入，中途失败保留现场，不自动回滚。
整批写前比对完整文件 SHA-256，不能判断片段或任意改写的来源。
空文件和常见许可证文件名（LICENSE、LICENCE、COPYING 及常用扩展名）不参与内容拦截。
许可证按原生文件名识别，改名输出仍受检查。路径保护始终生效。
调用方须持续持有写锁，禁止并发换链。该工具不提供系统级写入隔离。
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


def _license_file(path: Path) -> bool:
    name, _, extension = path.name.casefold().partition(".")
    return name in {"license", "licence", "copying"} and extension in {"", "md", "txt", "rst"}


class NativeGuard:
    def __init__(self, skills: Path, *copies: Path):
        self.roots = [p.absolute() for p in [*(skills / n for n in NAMES), *copies]]

    def snapshot(self) -> dict[str, Entry]:
        entries = {}

        def visit(path, ancestors):
            # lstat 只保留末段链接。逐段展开父路径，记录每一跳，不遍历无关兄弟。
            current = Path(path.anchor)
            pending = list(reversed(path.parent.parts[1:]))
            hops = 0
            while pending:
                part = pending.pop()
                if part == "..":
                    current = current.parent
                    continue
                node = current / part
                link = node.lstat()
                if not stat.S_ISLNK(link.st_mode):
                    current = node
                    continue
                hops += 1
                if hops > 40:
                    raise GuardError(f"Too many links: {path}")
                raw = os.readlink(node)
                entries[str(node)] = Entry(link.st_dev, link.st_ino, link.st_mode,
                                           link.st_mtime_ns, raw, "")
                target_path = current / raw
                current = Path(target_path.anchor)
                pending.extend(reversed(target_path.parts[1:]))
            path = current / path.name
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
        parents = {parent for p in protected | set(self.roots) | set(map(Path, before)) for parent in p.parents}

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

    def execute(self, before, *, writes=(), installs=()) -> None:
        """锁内执行整批 (目标, bytes) 和 (源文件, 目标)。父目录须已存在。"""
        files = [(Path(dst).absolute(), data) for dst, data in writes]
        copies = [(Path(src).absolute(), Path(dst).absolute()) for src, dst in installs]
        self.preflight(before, writes=[dst for dst, _ in files], installs=copies)
        for src, dst in copies:
            if not src.is_file():
                raise GuardError(f"Expected regular source: {src}")
            files.append((dst, src.read_bytes()))
        native_digests = {
            entry.sha256 for path, entry in before.items()
            if entry.sha256 and not _license_file(Path(path))
        }
        for dst, data in files:
            if type(data) is not bytes or not dst.parent.is_dir():
                raise GuardError(f"Invalid file write: {dst}")
            if data and hashlib.sha256(data).hexdigest() in native_digests:
                raise GuardError(f"Native content copy: {dst}")
            if dst.is_symlink() or (dst.exists() and not dst.is_file()):
                raise GuardError(f"Expected regular destination: {dst}")
        for dst, data in files:
            try:
                dst.write_bytes(data)
            finally:
                self.verify(before)
