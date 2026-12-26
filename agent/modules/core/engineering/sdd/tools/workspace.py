"""Read-only SDD workspace resolution."""

from pathlib import Path


class WorkspaceError(ValueError):
    """Selection needs clarification."""


def _active(path):
    return (path.name.startswith("feature-") and path.name != "feature-"
            and path.resolve().parent.name != "archive"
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
            raise WorkspaceError(f"无效 Feature 引用 {ref}")
        candidate = candidate.resolve()
        if root is not None and candidate.parent != base:
            raise WorkspaceError(f"引用超出指定根目录 {base}")
        if selected is not None and selected != candidate:
            raise WorkspaceError(f"Feature 引用冲突 {selected} 与 {candidate}")
        selected = candidate
    feature = selected or _unique(base)
    if ticket is not None and issue is not None and resolve_issue(feature, issue) != ticket:
        raise WorkspaceError(f"工单引用冲突 {ticket} 与 {issue}")
    return feature


def _unique(base):
    candidates = sorted(p for p in base.glob("feature-*") if _active(p))
    if len(candidates) != 1:
        raise WorkspaceError(f"请指定活动 Feature，候选 {candidates}")
    return candidates[0]


def resolve_issue(feature, issue):
    """Return an existing ticket path. Content validation belongs to check."""
    if not _active(Path(feature)):
        raise WorkspaceError(f"无效活动 Feature {feature}")
    directory = Path(feature).resolve() / "issues"
    ref = Path(issue)
    if ref.suffix == ".md":
        path = directory / ref if ref.parent == Path(".") else directory.parent / ref
        matches = [path] if path.is_file() else []
    else:
        owner, _, number = str(issue).rpartition("#")
        if owner and owner != directory.parent.name:
            raise WorkspaceError(f"工单不属于当前 Feature {issue}")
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
        raise WorkspaceError(f"无效活动 Feature {feature}")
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
