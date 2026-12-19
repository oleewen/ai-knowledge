"""Managed block updates for INDEX-GUIDE-style navigation.

Only Foundation ``common/markdown.body_regions`` locates valid body bytes; the
parser is never duplicated. Writes are fed from pure text transforms and only
touch declared managed regions; all bytes outside stay verbatim.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Optional

ENTITY_BEGIN = "<!-- docs-build:entity-index:begin -->"
ENTITY_END = "<!-- docs-build:entity-index:end -->"
ENTITY_BEGIN_LEGACY = "<!-- docs-build:entity-index -->"
ENTITY_END_LEGACY = "<!-- /docs-build:entity-index -->"

_BODY_REGIONS: Callable[[bytes], tuple[list[tuple[int, int]], bool]] | None = None


def _load_body_regions():
    """Import Foundation ``body_regions`` through the public package (no path scan)."""
    from modules.core.foundation.common.markdown import body_regions

    return body_regions


def body_regions(content: bytes) -> tuple[list[tuple[int, int]], bool]:
    global _BODY_REGIONS
    if _BODY_REGIONS is None:
        _BODY_REGIONS = _load_body_regions()
    return _BODY_REGIONS(content)


def _as_text(text) -> str:
    """Copy input to str. Never write back to bytes/bytearray inputs."""
    if isinstance(text, str):
        return text
    if isinstance(text, (bytes, bytearray)):
        return bytes(text).decode("utf-8")
    raise TypeError("text 须为文本")


def markdown_body(existing: str) -> str:
    """Mask metadata/code while retaining character offsets and line endings."""
    raw = existing.encode("utf-8")
    regions, safe_end = body_regions(raw)
    if not safe_end:
        raise ValueError("INDEX-GUIDE.md 存在未闭合的 frontmatter 或代码围栏，拒绝改写")
    pieces = []
    offset = 0
    for start, end in regions:
        pieces.append(re.sub(r"[^\r\n]", " ", raw[offset:start].decode("utf-8")))
        pieces.append(raw[start:end].decode("utf-8"))
        offset = end
    pieces.append(re.sub(r"[^\r\n]", " ", raw[offset:].decode("utf-8")))
    return "".join(pieces)


def _chapter_number(title: str) -> Optional[int]:
    """Return chapter 3/4 for Chinese or Arabic knowledge-guide headings."""
    if re.match(r"^(?:三、|3[. 、])", title):
        return 3
    if re.match(r"^(?:四、|4[. 、])", title):
        return 4
    return None


def _chapter_bounds(existing: str) -> tuple[str, dict[int, list[tuple[int, int, int]]]]:
    """Return masked body and chapter bounds for chapters three/four."""
    body = markdown_body(existing)
    headings = list(re.finditer(r"^##[ \t]+([^\r\n]*)", body, re.MULTILINE))
    chapters: dict[int, list[tuple[int, int, int]]] = {}
    for index, heading in enumerate(headings):
        number = _chapter_number(heading.group(1).strip())
        if number not in (3, 4):
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        chapters.setdefault(number, []).append((heading.start(), heading.end(), end))
    return body, chapters


def chapter_four_bounds(existing: str) -> tuple[int, int]:
    """Locate the legacy chapter-four entity navigation section."""
    _, chapters = _chapter_bounds(existing)
    entries = chapters.get(4, [])
    if len(entries) != 1:
        raise ValueError("INDEX-GUIDE.md 须有唯一实体导航标题")
    _, heading_end, chapter_end = entries[0]
    return heading_end, chapter_end


def _navigation_sections(
    existing: str,
    ignore_span: Optional[tuple[int, int]] = None,
) -> tuple[str, list[tuple[int, int, int]]]:
    """Find entity navigation sections: ### 3.2 (canonical) or legacy ### 4.5.

    A generated block may contain H3 links such as ``### 视角入口``. Those
    headings are part of the block and must not truncate its section bounds.
    """
    body, chapters = _chapter_bounds(existing)
    sections: list[tuple[int, int, int]] = []
    headings = re.finditer(r"^###[ \t]+(3\.2|4\.5)(?:[ \t]+[^\r\n]*)?\r?\n", body, re.MULTILINE)
    for heading in headings:
        number = 3 if heading.group(1).startswith("3") else 4
        for chapter_start, _, chapter_end in chapters.get(number, []):
            if chapter_start < heading.start() < chapter_end:
                section_end = chapter_end
                following = re.finditer(r"^#{1,3}[ \t]+", body[heading.end():chapter_end], re.MULTILINE)
                for candidate in following:
                    candidate_start = heading.end() + candidate.start()
                    if ignore_span and ignore_span[0] <= candidate_start < ignore_span[1]:
                        continue
                    section_end = candidate_start
                    break
                sections.append((heading.start(), heading.end(), section_end))
                break
    return body, sections


def entity_block_span(existing: str) -> Optional[tuple[int, int]]:
    """Return the unique complete managed block, or fan out on malformed markers."""
    body = markdown_body(existing)
    pairs = ((ENTITY_BEGIN, ENTITY_END), (ENTITY_BEGIN_LEGACY, ENTITY_END_LEGACY))
    present = [(begin, end) for begin, end in pairs if begin in body or end in body]
    if not present:
        return None
    if len(present) != 1:
        raise ValueError("实体导航混用新旧标记")
    begin, end = present[0]
    if body.count(begin) != 1 or body.count(end) != 1:
        raise ValueError("实体导航标记残缺或重复")
    start, finish = body.index(begin), body.index(end)
    if finish < start:
        raise ValueError("实体导航结束标记位于开始标记之前")
    marker_span = (start, finish + len(end))
    _, sections = _navigation_sections(existing, ignore_span=marker_span)
    containing = [
        (section_start, section_end)
        for section_start, _, section_end in sections
        if section_start <= marker_span[0] and marker_span[1] <= section_end
    ]
    if len(containing) != 1:
        raise ValueError("实体导航标记须完整位于 ### 3.2 或 ### 4.5 导航段内，禁止跨段替换")
    return marker_span


def update_block(text, payload) -> str:
    """Replace the entity navigation block via a marked span or ### 3.2 section.

    Idempotent for identical input. Repeated, incomplete or mixed markers raise
    ``ValueError`` without mutating the caller's text object.
    """
    if not isinstance(payload, str):
        raise TypeError("payload 须为实体块文本")
    existing = _as_text(text)
    newline = "\r\n" if "\r\n" in existing else "\n"
    block = payload.replace("\r\n", "\n").rstrip().replace("\n", newline) + newline
    span = entity_block_span(existing)
    if span:
        start, end = span
        return existing[:start] + block.rstrip() + existing[end:]
    _, sections = _navigation_sections(existing)
    if len(sections) != 1:
        raise ValueError("INDEX-GUIDE.md 须有唯一「### 3.2」或「### 4.5」导航段，或实体块标记")
    _, heading_end, section_end = sections[0]
    return existing[:heading_end] + newline + block + newline + existing[section_end:]


__all__ = [
    "ENTITY_BEGIN",
    "ENTITY_BEGIN_LEGACY",
    "ENTITY_END",
    "ENTITY_END_LEGACY",
    "body_regions",
    "chapter_four_bounds",
    "entity_block_span",
    "markdown_body",
    "update_block",
]
