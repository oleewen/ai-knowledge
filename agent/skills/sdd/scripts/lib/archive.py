import ctypes
import os
import re
import sys
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .acceptance import acceptance_errors
from .ownership import locked, read_record, snapshot
from .workspace import resolve_feature
from .tickets import Snapshot, outside_fences, parse_markdown


def move_exclusive(source, target):
    # POSIX rename alone can replace an empty directory created after preflight.
    libc = ctypes.CDLL(None, use_errno=True)
    name, flag = ("renameatx_np", 4) if sys.platform == "darwin" else ("renameat2", 1)
    rename = getattr(libc, name, None)
    if rename is None:
        raise ValueError("系统不支持排他归档")
    with ExitStack() as stack:
        args = []
        for path in (source, target):
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            args.extend((fd, os.fsencode(path.name)))
        if rename(*args, flag):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error), str(target))


def materials(feature):
    if feature.is_symlink() or not feature.is_dir():
        raise ValueError(f"无效归档目录 {feature}")
    entries = {Path("."): feature.stat().st_ino}
    for path in feature.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"无法安全归档 {path}")
        entries[path.relative_to(feature)] = path.stat().st_ino if path.is_dir() else snapshot(path)
    return entries


def mask_inline_code(line):
    # Outside code an odd backslash escapes only the first tick. Inside
    # code backslashes are literal, so index closers by their full length.
    runs = list(re.finditer(r"(?<!\\)(\\*)(`+)", line))
    nearest = {}
    spans = []
    for run in reversed(runs):
        width = len(run[2])
        escaped = len(run[1]) % 2
        end = nearest.get(width - escaped)
        if end is not None:
            spans.append((run.start(2) + escaped, end))
        nearest[width] = run.end()

    parts = []
    cursor = 0
    for start, end in reversed(spans):
        if start >= cursor:
            parts.extend((line[cursor:start], "CODE"))
            cursor = end
    return "".join(parts) + line[cursor:]


def markdown_prose(text):
    content = text.encode()
    yield from _prose(outside_fences(content, parse_markdown(content)))


def _prose(content):
    paragraph_depth = None
    list_indent = None
    for line in content.decode().splitlines(keepends=True):
        quote = re.match(r"(?: {0,3}>[ \t]?)*", line)[0]
        body = line[len(quote):]
        indent = len(body) - len(body.lstrip(" \t"))
        depth = quote.count(">")
        if depth != paragraph_depth:
            paragraph_depth = None
        if list_indent and (depth != list_indent[0] or body.strip() and indent < list_indent[1]):
            list_indent = None
        # Keep possible list continuations for conservative reference checks.
        if paragraph_depth is None and not list_indent and (indent >= 4 or "\t" in body[:indent]):
            continue
        if marker := re.match(r" {0,3}(?:[-+*]|[0-9]{1,9}[.)])[ \t]+", body):
            list_indent = depth, marker.end()
            body = body[marker.end():]
        elif list_indent:
            body = body[list_indent[1]:]

        # Indented code cannot interrupt a paragraph, at the same quote depth.
        paragraph_depth = None
        if body.strip() and not re.match(r" {0,3}#{1,6}(?:\s|$)", body):
            paragraph_depth = depth
        yield mask_inline_code(line)


def reference_destinations(text):
    # Container markers can recur on each line of a label or destination.
    prose = re.sub(r"(?m)^[ \t]*(?:(?:>|(?:[-+*]|[0-9]{1,9}[.)])[ \t])[ \t]*)*", "", text)
    for definition in re.finditer(r"(?m)^\[(?!\^)(?:\\[^\n]|[^\\\[\]])+\]:[ \t]*\n?", prose):
        destination = re.compile(r"<([^<>\n]*)>|([^\s<>]+)").match(prose, definition.end())
        if not destination:
            raise ValueError("无法判明归档引用目标")
        yield destination[1] if destination[1] is not None else destination[2]


def check_links(feature, target, entries, tickets=None):
    for relative in entries:
        if relative.suffix != ".md":
            continue
        path = feature / relative
        if tickets and path in tickets:
            text = "".join(_prose(tickets[path].prose))
        else:
            text = "".join(markdown_prose(path.read_text(encoding="utf-8")))
        links = re.findall(r"\]\(<?([^\s)>]+)>?(?:\s+[^)]*)?\)", text)
        links.extend(reference_destinations(text))
        for link in links:
            ref = urlsplit(link)
            if ref.scheme or ref.netloc or not ref.path:
                continue
            name = unquote(ref.path)
            current = (path.parent / name).resolve(strict=True)
            expected = target / current.relative_to(feature) if current.is_relative_to(feature) else current
            if (target / relative.parent / name).resolve() != expected:
                raise ValueError(f"归档将改变引用 {relative} → {link}")


def _check_target(target):
    parent = target.parent
    if (parent.is_symlink() or (parent.exists() and not parent.is_dir())
            or os.path.lexists(target)):
        raise ValueError(f"归档目标冲突 {target}")


def _preflight(feature, target, context=None):
    from .recovery.transfer import require_idle

    _check_target(target)
    require_idle(feature)
    entries = materials(feature)
    for name in (".sdd-owner", ".sdd-writer"):
        path = feature / name
        if read_record(path, snapshot(path)):
            raise ValueError("仍有活跃调度者")
    if Path("execution.yaml") in entries:
        from .recovery.baseline import verify_closed
        verify_closed(feature)
    view = Snapshot(feature)
    errors = acceptance_errors(feature, snapshot=view, context=context)
    if errors:
        raise ValueError("；".join(errors))
    check_links(feature, target, entries, view.tickets)
    return entries


def _verify_preflight(feature, target, entries):
    _check_target(target)
    if materials(feature) != entries:
        raise ValueError(f"预检期间 Feature 已改变 {feature}")


def preflight_checklist(items):
    """Check all approved (source, target, acceptance context) rows without moving."""
    checked = {}
    with ExitStack() as locks:
        for source, target, context in items:
            feature = resolve_feature(Path.cwd(), explicit=source, root=source.parent)
            if feature != source or target != feature.parent / "archive" / feature.name:
                raise ValueError(f"归档清单路径不符 {source} → {target}")
            if feature in checked:
                raise ValueError(f"归档清单重复 {feature}")
            if not isinstance(context, dict):
                raise ValueError(f"缺少验收上下文 {feature}")
            locks.enter_context(locked(feature))
            try:
                entries = _preflight(feature, target, context)
            except (OSError, ValueError, RuntimeError) as exc:
                raise ValueError(f"{feature}: {exc}") from exc
            checked[feature] = target, entries
        results = []
        for feature, (target, entries) in checked.items():
            _verify_preflight(feature, target, entries)
            # Keep file snapshots comparable after a JSON evidence round trip.
            manifest = {str(path): list(value) if isinstance(value, tuple) else value
                        for path, value in entries.items()}
            results.append(dict(state="completed", source=str(feature), target=str(target),
                                materials=manifest))
        return results


def archive(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root or ".sdd")
    target = feature.parent / "archive" / feature.name
    with locked(feature):
        entries = _preflight(feature, target)
        _verify_preflight(feature, target, entries)
        if args.apply:
            from .recovery.transfer import LOG
            target.parent.mkdir(exist_ok=True)
            move_exclusive(feature, target)
            try:
                if materials(target) != entries:
                    raise ValueError("归档材料已改变")
                check_links(target, target, entries)
                if Path(LOG) in entries:
                    temporary = target / LOG
                    if snapshot(temporary) != entries[Path(LOG)]:
                        raise ValueError("恢复材料发生变化")
                    temporary.unlink()
            except (OSError, ValueError, RuntimeError):
                if target.is_dir() and not target.is_symlink() and target.stat().st_ino == entries[Path(".")]:
                    move_exclusive(target, feature)
                raise
        return dict(ok=True, state="archived" if args.apply else "completed", target=str(target))
