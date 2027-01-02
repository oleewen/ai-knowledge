"""Read-only SDD workspace resolution."""

import hashlib
import json
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def locked(directory, *, read_only=False):
    try:
        import fcntl
    except ImportError:
        if read_only:
            yield False
            return
        raise ValueError("当前环境缺少 fcntl，无法安全加锁，已拒绝写入") from None

    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(f"正在写入 {directory}") from None
        yield True
    finally:
        os.close(fd)


class WorkspaceError(ValueError):
    """Selection needs clarification."""


SPEC_PREFIX = "spec-"


def is_spec_name(name):
    return name.startswith(SPEC_PREFIX) and name != SPEC_PREFIX


def in_consensus(directory):
    """Reserve both names for isolation, never for alternative lookup."""
    return any(part in ("consensus", "decision-consensus") for part in directory.parts)


def _active(path):
    parent = path.resolve().parent
    return (is_spec_name(path.name)
            and parent.name != "archive"
            and not in_consensus(parent)
            and not path.is_symlink() and path.is_dir())


def resolve_feature(workspace, *, root=None, explicit=None, context=None, associated=None, issue=None):
    base = (Path(workspace) / (root if root is not None else ".sdd")).resolve()
    selected = None
    ticket = None
    for ref in (explicit, context, associated):
        if ref is None:
            continue
        path = Path(ref)
        candidate = base / path if path.parent == Path(".") else Path(workspace) / path
        if candidate.parent.name == "issues":
            current = resolve_issue(candidate.parent.parent, candidate.absolute())
            if ticket is not None and ticket != current:
                raise WorkspaceError(f"工单引用冲突 {ticket} 与 {current}")
            ticket = current
            candidate = candidate.parent.parent
        if not _active(candidate):
            raise WorkspaceError(f"无效 Spec 引用 {ref}")
        candidate = candidate.resolve()
        if root is not None and candidate.parent != base:
            raise WorkspaceError(f"引用超出指定根目录 {base}")
        if selected is not None and selected != candidate:
            raise WorkspaceError(f"Spec 引用冲突 {selected} 与 {candidate}")
        selected = candidate
    feature = selected or _unique(base)
    if ticket is not None and issue is not None and resolve_issue(feature, issue) != ticket:
        raise WorkspaceError(f"工单引用冲突 {ticket} 与 {issue}")
    return feature


def _unique(base):
    candidates = sorted(p for p in base.glob(SPEC_PREFIX + "*") if _active(p))
    if len(candidates) != 1:
        raise WorkspaceError(f"请指定活动 Spec，候选 {candidates}")
    return candidates[0]


def resolve_issue(feature, issue):
    """Return an existing ticket path. Content validation belongs to check."""
    if not _active(Path(feature)):
        raise WorkspaceError(f"无效活动 Spec {feature}")
    directory = Path(feature).resolve() / "issues"
    ref = Path(issue)
    if ref.suffix == ".md":
        path = directory / ref if ref.parent == Path(".") else directory.parent / ref
        matches = [path] if path.is_file() else []
    else:
        owner, _, number = str(issue).rpartition("#")
        if owner and owner != directory.parent.name:
            raise WorkspaceError(f"工单不属于当前 Spec {issue}")
        matches = [p for p in directory.glob("*.md")
                   if p.is_file() and p.stem.split("-", 1)[0] == number]
    if len(matches) != 1:
        raise WorkspaceError(f"请明确工单引用 {issue}")
    ticket = matches[0]
    if directory.is_symlink() or ticket.is_symlink() or ticket.resolve().parent != directory:
        raise WorkspaceError(f"工单路径越界 {issue}")
    return ticket.resolve()


def export_materials(feature, names):
    """Return only explicitly selected bytes, leaving publication to the caller."""
    if not _active(Path(feature)):
        raise WorkspaceError(f"无效活动 Spec {feature}")
    base = Path(feature).resolve()
    result = {}
    for name in names:
        relative = Path(name)
        path = base / relative
        if (relative.is_absolute() or ".." in relative.parts
                or path.resolve() != path or not path.is_file()):
            raise WorkspaceError(f"无效导出路径 {name}")
        result[relative.as_posix()] = path.read_bytes()
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(path):
    if path.is_symlink():
        raise ValueError(f"拒绝符号链接 {path}")
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_mtime_ns, digest(path.read_bytes())


def verify(path, expected):
    if snapshot(path) != expected:
        raise ValueError(f"外部修改 {path}，停止写入并核查现场")


def valid_identity(value):
    return (isinstance(value, dict) and set(value) == {"machine", "host", "thread"}
            and all(isinstance(v, str) and v.isprintable() and v.strip() == v and v
                    for v in value.values()))


def read_record(path, version):
    if version is None:
        return None
    record = json.loads(path.read_bytes())
    verify(path, version)
    if record is None:
        return None
    keys = {"feature", "workspace", "run", "started_at", "proof"}
    # Legacy leases can finish and release, but cannot authorize new claims.
    if isinstance(record, dict) and record.get("mode") in ("single", "dispatch"):
        keys.add("mode")
        if "startup" in record:
            keys.add("startup")
        if record["mode"] == "single" and "resumed_claim" in record:
            keys.add("resumed_claim")
    if "mode" in keys and "session" in record and (
            record["session"] is None or valid_identity(record["session"])):
        keys.add("session")
    if (not isinstance(record, dict) or set(record) != keys
            or not all(isinstance(v, str) and v for k, v in record.items() if k != "session")
            or not record["proof"].isascii()
            or not Path(record["workspace"]).is_absolute()):
        raise ValueError(f"调度记录损坏 {path}")
    return record


def replay_consensus(root, mapping, old, expected):
    """Read a historical source using its independently verified digest."""
    target, recorded = mapping.get(old, (None, None))
    if recorded != expected or target is None:
        raise WorkspaceError("缺少匹配的迁移依据")
    path = root / target
    source = Path(old)
    if (source.parent != Path("decision-consensus") or target != f"consensus/{source.name}"
            or path.resolve() != path or not path.is_file()):
        raise WorkspaceError("迁移目标越界")
    data = path.read_bytes()
    if digest(data) != expected:
        raise WorkspaceError("无法还原共识原件")
    return data


class ConsensusPreview:
    """Read-only rehearsal. The caller owns the isolated copy and all writes."""

    def __init__(self, root, mapping, versions, edits):
        self.root = root
        self.mapping = mapping
        self.versions = versions
        self.edits = edits

    def remaining_moves(self):
        """Recognize only original files or their exact same-volume renames."""
        expected = self.versions.copy()
        remaining = {}
        for old, (target, sha) in self.mapping.items():
            source = self.root / old
            destination = self.root / target
            if source.exists():
                if destination.exists():
                    raise WorkspaceError(f"同名冲突 {destination}")
                remaining[source] = destination
            else:
                replay_consensus(self.root, self.mapping, old, sha)
                expected[destination] = expected.pop(source)
        if not remaining:
            for path, content in self.edits.items():
                current = snapshot(path)
                if current and current[-1] == digest(content):
                    expected[path] = current
        if _inventory(self.root) != expected:
            raise WorkspaceError("外部修改，停止切换")
        return remaining

    def pending(self):
        """Offer active edits only after all moves have been verified."""
        if self.remaining_moves():
            raise WorkspaceError("迁移未完成")
        return {p: data for p, data in self.edits.items() if p.read_bytes() != data}


def _inventory(root):
    if root.resolve() != root:
        raise WorkspaceError("须使用无符号链接的绝对根路径")
    versions = {}
    for folder in root.iterdir():
        if folder.name not in ("decision-consensus", "consensus", "archive") and not is_spec_name(folder.name):
            continue
        if folder.is_symlink() or not folder.is_dir():
            raise WorkspaceError(f"不安全的迁移目录 {folder}")
        for path in folder.rglob("*"):
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise WorkspaceError(f"不安全的迁移路径 {path}")
            if path.is_file():
                if path.stat().st_nlink != 1:
                    raise WorkspaceError(f"迁移文件存在硬链接 {path}")
                versions[path] = snapshot(path)
    return versions


def preview_consensus(root, *, originals, history, attachments):
    """Build a one-time map from a frozen copy and trusted archive inventory."""
    versions = _inventory(root)
    archived = {p: v[-1] for p, v in versions.items() if p.is_relative_to(root / "archive")}
    if archived != history:
        raise WorkspaceError("归档清单不匹配")
    mapping = {}
    extras = set()
    legacy = root / "decision-consensus"
    for path, version in versions.items():
        if not path.is_relative_to(legacy):
            continue
        if path.parent != legacy:
            raise WorkspaceError(f"须单独核实子目录 {path}")
        if path.suffix != ".md":
            extras.add(path)
            continue
        target = Path("consensus", path.name)
        mapping[str(path.relative_to(root))] = (str(target), version[-1])
    if not mapping or {root / key: sha for key, (_, sha) in mapping.items()} != originals:
        raise WorkspaceError("原版本依据缺失或摘要不符")
    if set(attachments) != extras or any(action != "keep" for action in attachments.values()):
        raise WorkspaceError("先单独核实附件归属与引用")
    edits = {}
    for path, version in versions.items():
        if path.suffix != ".md":
            continue
        data = path.read_bytes()
        verify(path, version)
        if b"decision-consensus/" not in data:
            continue
        if path in archived:
            # Validate legacy rows as well as Markdown link bindings.
            for _, end, sha in _consensus_links(root, path, data, mapping, archived=True):
                binding = re.match(rb"\)[ \t]+([0-9a-f]{64})(?=\s|$)", data[end:])
                if not binding or binding[1].decode() != sha:
                    raise WorkspaceError(f"归档绑定缺失或原稿摘要不符 {path}")
            continue
        if path in originals and not list(_consensus_links(root, path, data, mapping)):
            continue
        parts = path.relative_to(root).parts
        if not is_spec_name(parts[0]) or "evidence" in parts[1:-1]:
            raise WorkspaceError(f"受保护的材料含旧引用，须单独核对 {path}")
        edits[path] = _active_links(root, path, data, mapping)
    plan = ConsensusPreview(root, mapping, versions, edits)
    plan.remaining_moves()
    return plan


def _archive_rows(path, visible, mapping):
    # Table cells are inline code, so check them before masking code examples.
    for line in re.finditer(rb"(?m)^[^\n]+", visible):
        row = line[0].strip()
        table = b"|" in row and re.match(rb"\|?\s*`\.sdd/decision-consensus/", row)
        if table:
            match = re.match(rb"\|?\s*`\.sdd/([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*(?:\||$)", row)
        elif re.match(rb"(?:-\s+)?\.sdd/decision-consensus/", row):
            match = re.fullmatch(rb"(?:-\s+)?\.sdd/(\S+)\s+([0-9a-f]{64})", row)
        else:
            continue
        entry = mapping.get(match[1].decode()) if match else None
        if not entry or entry[1] != match[2].decode():
            raise WorkspaceError(f"归档绑定缺失或原稿摘要不符 {path}")
        if not table:
            visible[line.start():line.end()] = b" " * len(line[0])


def _consensus_links(root, path, data, mapping, *, archived=False):
    # Load Foundation only for previews, as standalone callers add only the skill root.
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    try:
        from modules.core.foundation.common.markdown import markdown_spans, parse_markdown
    finally:
        sys.path.pop(0)

    spans = markdown_spans(data, parse_markdown(data))
    if spans["diagnostics"]:
        raise WorkspaceError(f"须人工核对引用 {path}")
    visible = bytearray(data)
    for item in spans["fences"]:
        start, end = item["span"]
        visible[start:end] = b" " * (end - start)
    if archived:
        _archive_rows(path, visible, mapping)
    for start, end in spans["inline_code"]:
        visible[start:end] = b" " * (end - start)
    for start, end in spans["targets"]:
        target = data[start:end]
        match = re.fullmatch(rb"((?:\.\./)+decision-consensus/[^/#?\s]+)(?:[#?].*)?", target)
        if not match or target.count(b"decision-consensus/") != 1:
            continue
        ref = match[1].decode()
        resolved = (path.parent / ref).resolve()
        if not resolved.is_relative_to(root) or str(resolved.relative_to(root)) not in mapping:
            raise WorkspaceError(f"未映射引用 {ref}")
        visible[start:end] = b" " * (end - start)
        yield start, end, mapping[str(resolved.relative_to(root))][1]
    if b"decision-consensus/" in visible:
        raise WorkspaceError(f"须人工核对引用 {path}")


def _active_links(root, path, data, mapping):
    updated = bytearray(data)
    for start, end, _ in reversed(list(_consensus_links(root, path, data, mapping))):
        updated[start:end] = data[start:end].replace(b"decision-consensus/", b"consensus/", 1)
    return bytes(updated)
