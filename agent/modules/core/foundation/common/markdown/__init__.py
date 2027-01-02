"""Markdown byte ranges; keep all offsets relative to the original input."""
from functools import lru_cache
import re

RE_FENCE = re.compile(rb"^ {0,3}(`{3,}|~{3,})([^\r\n]*)\r?\n?$")
RE_QUOTE_PREFIX = re.compile(rb"^ {0,3}>[ \t]?")
RE_LIST_PREFIX = re.compile(rb"^( {0,3}(?:[-+*]|[0-9]{1,9}[.)]))( +|(?=\r?\n?$))")
RE_PARAGRAPH_BREAK = re.compile(
    rb"^ {0,3}(?:#{1,6}(?:[ \t]|$)|(?:=+|-+)[ \t]*$|"
    rb"(?:\*[ \t]*){3,}$|(?:_[ \t]*){3,}$|(?:-[ \t]*){3,}$|"
    rb"<(?:!--|\?|![A-Z]|!\[CDATA\[)|"
    rb"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|"
    rb"dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|"
    rb"h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|"
    rb"optgroup|option|p|param|pre|script|search|section|style|summary|table|tbody|td|textarea|"
    rb"tfoot|th|thead|title|tr|track|ul)(?:[ \t/>]|$))", re.IGNORECASE,
)


def is_paragraph_line(line: bytes) -> bool:
    """Identify text that can lazily continue a list or blockquote paragraph."""
    line = line.rstrip(b"\r\n")
    if not line.strip() or RE_PARAGRAPH_BREAK.match(line) or RE_QUOTE_PREFIX.match(line):
        return False
    if match := RE_FENCE.match(line):
        ticks, remainder = match.groups()
        if ticks[:1] != b"`" or b"`" not in remainder:
            return False
    if match := RE_LIST_PREFIX.match(line):
        marker = match.group(1).lstrip()
        # Only nonempty bullets and ordered items starting at 1 interrupt paragraphs.
        if line[match.end():].strip() and (len(marker) == 1 or marker in (b"1.", b"1)")):
            return False
    return True


@lru_cache(maxsize=1)
def _scan(content: bytes):
    """Locate body bytes outside metadata and code; report safe EOF appends."""
    offset = 0
    section_start = 0
    fence = None
    # Zero denotes a blockquote; positive widths are list continuation indents.
    containers: list[int] = []
    paragraph_open = False
    indented_code = False
    in_frontmatter = False
    lines = {}
    closed = set()
    regions = []
    excluded = []
    opening = 0
    for line_number, line in enumerate(content.splitlines(keepends=True)):
        if line_number == 0 and line.removeprefix(b"\xef\xbb\xbf").strip() == b"---":
            in_frontmatter = True
            offset += len(line)
            continue
        if in_frontmatter:
            offset += len(line)
            if line.rstrip(b" \t\r\n") in (b"---", b"..."):
                excluded.append(("frontmatter", 0, offset))
                in_frontmatter = False
                section_start = offset
            continue

        line_size = len(line)
        line = line.expandtabs(4)
        continued = []
        for width in containers:
            if width == 0:
                prefix = RE_QUOTE_PREFIX.match(line)
                if prefix is None:
                    break
                line = line[prefix.end():]
            elif line.strip():
                if not line.startswith(b" " * width):
                    break
                line = line[width:]
            continued.append(width)
        # A sibling item may start at any number, unlike a new list interrupting
        # an ordinary paragraph. It starts its own paragraph/code state.
        sibling_item = (len(continued) < len(containers)
                        and containers[len(continued)] > 0
                        and RE_LIST_PREFIX.match(line) is not None)
        if sibling_item:
            paragraph_open = False
        lazy = (fence is None and paragraph_open and len(continued) < len(containers)
                and is_paragraph_line(line))
        if lazy:
            continued = containers
        # Leaving any enclosing item or quote also ends its fenced example.
        if fence is not None and len(continued) < len(containers):
            excluded.append(("fence", opening, offset))
            fence = None
            section_start = offset
        containers = continued
        if fence is None and not lazy:
            while True:
                if prefix := RE_QUOTE_PREFIX.match(line):
                    containers.append(0)
                    line = line[prefix.end():]
                    paragraph_open = False
                elif prefix := RE_LIST_PREFIX.match(line):
                    if paragraph_open and is_paragraph_line(line):
                        break
                    marker, padding = prefix.groups()
                    # Five or more spaces leave indented content after one separator.
                    width = len(marker) + (len(padding) if 1 <= len(padding) <= 4 else 1)
                    containers.append(width)
                    line = line[width:]
                    paragraph_open = False
                else:
                    break
        # Indented code cannot interrupt a paragraph. Container indentation has
        # already been removed, so list continuation text remains body content.
        if fence is None:
            if (line.startswith(b"    ") and not paragraph_open
                    or indented_code and not line.strip()):
                regions.append((section_start, offset))
                section_start = offset + line_size
                excluded.append(("indented_code", offset, section_start))
                indented_code = True
                paragraph_open = False
                offset += line_size
                continue
            indented_code = False
        block_start = not paragraph_open or not line.strip() or RE_PARAGRAPH_BREAK.match(line)
        lines[offset] = (tuple(containers), len(line), bool(block_start))
        match = RE_FENCE.match(line)
        if match:
            ticks, remainder = match.groups()
            if fence is None:
                if ticks[:1] != b"`" or b"`" not in remainder:
                    regions.append((section_start, offset))
                    opening = offset
                    fence = ticks
            elif (ticks[:1] == fence[:1]
                  and len(ticks) >= len(fence) and not remainder.strip()):
                closed.add(opening)
                excluded.append(("fence", opening, offset + line_size))
                fence = None
                section_start = offset + line_size
        paragraph_open = (fence is None and is_paragraph_line(line)
                          and (paragraph_open or not line.startswith(b"    ")))
        offset += line_size
    safe_append = fence is None and not in_frontmatter
    if safe_append:
        regions.append((section_start, len(content)))
    else:
        excluded.append(("frontmatter" if in_frontmatter else "fence", opening, len(content)))
    return regions, safe_append, excluded, lines, closed


def body_regions(content: bytes):
    regions, safe, *_ = _scan(content)
    return regions.copy(), safe


def parse_markdown(content: bytes):
    """Report ATX sections and safe byte ranges without normalizing line endings."""
    regions, safe, excluded, *_ = _scan(content)
    sections = []
    stack = []
    for start, end in regions:
        offset = start
        for raw in content[start:end].splitlines(keepends=True):
            line = raw.rstrip(b"\r\n")
            if offset == 0 and line.startswith(b"\xef\xbb\xbf"):
                line = line[3:]
                start_byte = 3
            else:
                start_byte = offset
            match = re.fullmatch(rb" {0,3}(#{1,6})(?:[ \t]+(.*))?", line)
            if match:
                level = len(match[1])
                while stack and stack[-1]["level"] >= level:
                    stack.pop()["end_byte"] = start_byte
                text = re.sub(rb"[ \t]+#+[ \t]*$", b"", match[2] or b"")
                item = dict(heading=text.strip().decode("utf-8"), level=level,
                            start_byte=start_byte, end_byte=len(content))
                stack.append(item)
                sections.append(item)
            offset += len(raw)
    diagnostics = [] if safe else [{"code": "unclosed_" + excluded[-1][0],
                                    "span": excluded[-1][1:]}]
    return dict(body_regions=regions.copy(), safe_eof_append=safe, sections=sections,
                excluded=[dict(kind=k, start_byte=a, end_byte=b) for k, a, b in excluded],
                diagnostics=diagnostics)


def markdown_spans(content: bytes, parsed: dict) -> dict:
    """Query original half-open byte spans using the matching block scan."""
    regions, _, excluded, lines, closed = _scan(content)
    if (parsed["body_regions"] != regions or
            [(x["kind"], x["start_byte"], x["end_byte"]) for x in parsed["excluded"]] != excluded):
        parsed = parse_markdown(content)
    body = []
    fences = []
    diagnostics = []
    for start, end in parsed["body_regions"]:
        for raw in content[start:end].splitlines(keepends=True):
            body.append(dict(span=(start, start + len(raw)), containers=lines[start][0]))
            start += len(raw)
    for kind, start, end in excluded:
        if kind != "fence":
            continue
        containers, size, _ = lines[start]
        first = content[start:end].splitlines(keepends=True)[0].expandtabs(4)
        marker, info = RE_FENCE.match(first[-size:]).groups()
        fences.append(dict(span=(start, end), containers=containers, marker=marker.decode(),
                           language=(info.split() or [b""])[0].decode(), closed=start in closed))
        if start not in closed:
            diagnostics.append(dict(code="unclosed_fence", span=(start, end)))
    diagnostics.extend(d.copy() for d in parsed["diagnostics"] if d["code"] != "unclosed_fence")
    code = []
    targets = []
    labels = set()
    for start, end in _blocks(body, lines):
        _links(content, content[start:end], start, lines, labels, targets, code, diagnostics)
    targets.sort()
    diagnostics.sort(key=lambda item: item["span"])
    return dict(body=body, fences=fences, inline_code=code, targets=targets,
                diagnostics=diagnostics)


def _blocks(body, lines):
    start = end = 0
    for item in body:
        left, right = item["span"]
        if left != end or lines[left][2]:
            if start < end:
                yield start, end
            start = left
        end = right
    if start < end:
        yield start, end


_TOKEN = re.compile(rb"\[|\](\([ \t]*)?|`+")
_TICKS = re.compile(rb"`+")


def _escaped(raw, start):
    pos = start
    while pos and raw[pos - 1:pos] == b"\\":
        pos -= 1
    return (start - pos) % 2 == 1


def _after_code(raw, base, match, code, diagnostics):
    # An odd backslash run escapes only the first backtick.
    start = match.start() + _escaped(raw, match.start())
    width = match.end() - start
    if not width:
        return match.end()
    for close in _TICKS.finditer(raw, match.end()):
        if close.end() - close.start() == width:
            code.append((base + start, base + close.end()))
            return close.end()
    diagnostics.append(dict(code="unclosed_inline_code", span=(base + start, base + len(raw))))
    return len(raw)


_TITLE = re.compile(rb"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\))[ \t]*""")
_SPACE = re.compile(rb"[ \t\r\n]*")


def _after_title(raw, pos):
    close = _SPACE.match(raw, pos).end()
    if close > pos and (title := _TITLE.match(raw, close)):
        return _SPACE.match(raw, title.end()).end()
    return close


def _inline_targets(raw, base, cursor, limit, openers, targets, code, diagnostics):
    # Consume code and complete links in source order. Neither can open
    # inside the other’s content, but a link label may contain code.
    while match := _TOKEN.search(raw, cursor, limit):
        cursor = match.end()
        if match[0].startswith(b"`"):
            cursor = _after_code(raw, base, match, code, diagnostics)
            continue
        if _escaped(raw, match.start()):
            continue
        if match[0] == b"[":
            openers.append(match.start())
            continue
        if not openers:
            continue
        opener = openers.pop()
        if match[1] is None:
            continue
        # Even an unbalanced bare destination owns the scanned token.
        # Resume at its boundary instead of trying every nested opener.
        target, cursor = _destination(raw, _SPACE.match(raw, cursor).end())
        if target:
            start, end = target
            close = _after_title(raw, cursor)
            if raw.startswith(b")", close):
                cursor = close + 1
                # Targets are emitted in source order. A target inside this
                # label makes the outer link ambiguous, including its title.
                if targets and targets[-1][0] > base + opener:
                    diagnostics.append(dict(code="ambiguous_link",
                                            span=(base + opener, base + cursor)))
                else:
                    targets.append((base + start, base + end))
                continue
        diagnostics.append(dict(code="unclosed_link", span=(base + opener, base + match.end())))
    return cursor


def _destination(raw, start):
    """Return optional bounds and the resume cursor, including on failure."""
    if raw.startswith(b"<", start):
        match = re.compile(rb"<([^<>\r\n]*)>").match(raw, start)
        if match:
            return (start + 1, match.end() - 1), match.end()
        return None, start + 1
    depth = 0
    pos = start
    while pos < len(raw):
        char = raw[pos:pos + 1]
        if char == b"\\" and pos + 1 < len(raw):
            pos += 1
        elif char == b"(":
            depth += 1
        elif char == b")":
            if depth == 0:
                break
            depth -= 1
        elif char.isspace():
            break
        pos += 1
    return (None if depth else (start, pos)), pos


def _definition(text):
    match = re.match(rb" {0,3}\[((?:\\.|[^\\\[\]])+)\]:", text)
    if not match:
        return None
    # A possible ]: inside code belongs to the inline scanner instead.
    width = 0
    for ticks in _TICKS.finditer(text, match.start(1), match.end(1)):
        size = ticks.end() - ticks.start()
        if not width:
            width = size - _escaped(text, ticks.start())
        elif size == width:
            width = 0
    return None if width else match


def _links(content, visible, base, lines, labels, targets, code, diagnostics):
    # Replace container prefixes with spaces so continuation whitespace
    # preserves the original byte positions, including tabs and CRLF.
    block = bytearray(visible)
    rows = []
    origin = base
    for raw in visible.splitlines(keepends=True):
        end = base + len(raw)
        containers, size, _ = lines[base]
        # Only the prefix is tab-expanded by the block scanner for positioning.
        skip = len(content[base:end].expandtabs(4)) - size
        prefix = 0
        column = 0
        while column < skip:
            column += 4 - column % 4 if content[base + prefix] == 9 else 1
            prefix += 1
        block[base - origin:base - origin + prefix] = b" " * prefix
        rows.append((base + prefix, end, containers))
        base = end

    pending = None
    title_container = None
    # Soft breaks preserve label depth. Definitions interrupt labels.
    openers = []
    cursor = 0
    for start, end, containers in rows:
        if cursor >= end - origin:
            continue
        text = bytes(block[start - origin:end - origin]).rstrip(b"\r\n")
        definition = cursor <= start - origin and _definition(text)
        if title_container == containers:
            title = _TITLE.match(block, start - origin + len(text) - len(text.lstrip()))
            if title and (title.end() == len(block) or block[title.end()] in b"\r\n"):
                cursor = title.end()
                title_container = None
                continue
        title_container = None
        if pending and (definition or containers != pending["containers"] or not text.strip()):
            diagnostics.append(pending["error"])
            pending = None

        if definition:
            openers.clear()
            label = " ".join(definition[1].decode().casefold().split())
            span = (start + definition.start(1), start + definition.end(1))
            if label in labels:
                diagnostics.append(dict(code="ambiguous_reference", span=span))
            labels.add(label)
            error = dict(code="missing_reference_target", span=span)
            start += definition.end()
            text = text[definition.end():]
            if not text.strip():
                pending = dict(containers=containers, error=error)
                continue
        elif pending:
            error = pending["error"]
            pending = None
        else:
            cursor = _inline_targets(
                block, origin, max(cursor, start - origin), end - origin,
                openers, targets, code, diagnostics)
            continue

        # Same-line and continued definitions consume exactly the same syntax.
        target, pos = _destination(text, len(text) - len(text.lstrip()))
        if not target or (pos < len(text) and not text[pos:pos + 1].isspace()):
            diagnostics.append(error)
            cursor = start - origin + pos
        else:
            left, right = target
            targets.append((start + left, start + right))
            if not text[pos:].strip():
                title_container = containers
                continue
            cursor = _after_title(block, start - origin + pos)
        cursor = _inline_targets(
            block, origin, cursor, end - origin, openers, targets, code, diagnostics)
    if pending:
        diagnostics.append(pending["error"])
