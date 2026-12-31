"""Read-only SDD workspace resolution."""

import hashlib
import json
from pathlib import Path

__all__ = ("WorkspaceError", "resolve_feature", "resolve_issue", "export_materials")


class WorkspaceError(ValueError):
    """Selection needs clarification."""


SPEC_PREFIX = "spec-"


def is_spec_name(name):
    return name.startswith(SPEC_PREFIX) and name != SPEC_PREFIX


def _active(path):
    return (is_spec_name(path.name)
            and path.resolve().parent.name not in ("archive", "decision-consensus")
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
