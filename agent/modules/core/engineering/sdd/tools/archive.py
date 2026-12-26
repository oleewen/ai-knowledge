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
    paragraph_depth = None
    fence = None
    list_indent = None
    for line in text.splitlines(keepends=True):
        if fence:
            prefix, closing = fence
            if match := prefix.match(line):
                if closing.fullmatch(line, match.end()):
                    fence = None
                continue
            # Leaving a quote ends even an unclosed fence.
            fence = None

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

        opening = re.match(r" {0,3}(`{3,}(?!`)|~{3,})", body)
        if opening and (opening[1][0] == "~" or "`" not in body[opening.end():]):
            padding = " " * list_indent[1] if list_indent else ""
            prefix = re.compile(r" {0,3}>[ \t]?" * depth + padding)
            closing = re.compile(r" {0,3}" + opening[1] + r"+\s*")
            paragraph_depth = None
            fence = prefix, closing
            continue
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


def check_links(feature, target, entries):
    for relative in entries:
        if relative.suffix != ".md":
            continue
        path = feature / relative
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


def archive(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root or ".sdd")
    target = feature.parent / "archive" / feature.name
    with locked(feature):
        parent = target.parent
        if (parent.is_symlink() or (parent.exists() and not parent.is_dir())
                or os.path.lexists(target)):
            raise ValueError(f"归档目标冲突 {target}")
        entries = materials(feature)
        for name in (".sdd-owner", ".sdd-writer"):
            path = feature / name
            if read_record(path, snapshot(path)):
                raise ValueError("仍有活跃调度者")
        errors = acceptance_errors(feature)
        if errors:
            raise ValueError("；".join(errors))
        check_links(feature, target, entries)
        if materials(feature) != entries:
            raise ValueError("预检期间 Feature 已改变")
        if args.apply:
            target.parent.mkdir(exist_ok=True)
            move_exclusive(feature, target)
            try:
                if materials(target) != entries:
                    raise ValueError("归档材料已改变")
                check_links(target, target, entries)
            except (OSError, ValueError, RuntimeError):
                if target.is_dir() and not target.is_symlink() and target.stat().st_ino == entries[Path(".")]:
                    move_exclusive(target, feature)
                raise
        return dict(ok=True, state="archived" if args.apply else "completed", target=str(target))
