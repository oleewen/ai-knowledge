"""七技能批次保护。调用方持有写锁，显式登记完整技能目录和所有额外技能副本。

guard = NativeGuard(Path.home() / ".agents/skills", Path("agent/skills/grilling"))
before = guard.snapshot()
guard.execute(before, sources=[input_file], writes=[(output, b"data")], installs=[(source, destination)])

仅复制普通文件内容。整批预检后依次写入，中途失败保留现场，不自动回滚。
整批写前检查输出是否含非空原生文件的完整字节，含许可证和前后包裹的原文。
生成或改写时须用 sources 逐文件声明输入，原生来源禁止派生。未声明来源的片段或
任意改写无法可靠识别，须独立复审来源与变更。短原文也可能匹配无关输出。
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

    def preflight(self, before, *, sources=(), writes=(), installs=()) -> None:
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

        for source in sources:
            check(source)
            if not Path(source).is_file():
                raise GuardError(f"Expected regular input: {source}")
        for path in writes:
            check(path)
        for source, destination in installs:
            check(source)
            check(destination, install=True)

    def execute(self, before, *, sources=(), writes=(), installs=()) -> None:
        """锁内执行整批 (目标, bytes) 和 (源文件, 目标)。父目录须已存在。"""
        files = [(Path(dst).absolute(), data) for dst, data in writes]
        copies = [(Path(src).absolute(), Path(dst).absolute()) for src, dst in installs]
        inputs = [Path(src).absolute() for src in sources]
        self.preflight(before, sources=inputs, writes=[dst for dst, _ in files], installs=copies)
        for src, dst in copies:
            if not src.is_file():
                raise GuardError(f"Expected regular source: {src}")
            files.append((dst, src.read_bytes()))
        originals = set()
        for path, entry in before.items():
            if entry.sha256:
                content = Path(path).read_bytes()
                if hashlib.sha256(content).hexdigest() != entry.sha256:
                    raise GuardError(f"Native skill drift: {path}")
                if content:
                    originals.add(content)
        for source in inputs:
            payload = source.read_bytes()
            if any(original in payload for original in originals):
                raise GuardError(f"Native input copy: {source}")
        for dst, data in files:
            if type(data) is not bytes or not dst.parent.is_dir():
                raise GuardError(f"Invalid file write: {dst}")
            if any(original in data for original in originals):
                raise GuardError(f"Native content copy: {dst}")
            if dst.is_symlink() or (dst.exists() and not dst.is_file()):
                raise GuardError(f"Expected regular destination: {dst}")
        for dst, data in files:
            try:
                dst.write_bytes(data)
            finally:
                self.verify(before)
