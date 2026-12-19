"""Keyword tagging: vocabulary, candidate discovery, marking and excerpt.

The tag package never changes facts: tags are for retrieval only, not a fact
basis. Candidate selection is by the user; writes touch only managed regions
(code-fenced keyword appendix, marks, excerpt table) and never third-column
pending-archive markers or human prose.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

PERSPECTIVE_ORDER = ("业务架构", "产品架构", "应用架构", "技术架构", "数据架构")


class TagError(ValueError):
    """Vocabulary, selection or managed-region update is invalid."""


@dataclass(frozen=True)
class Vocabulary:
    keywords: tuple[str, ...] = ()
    ignores: tuple[str, ...] = ()

    def with_ignores(self, extra: Iterable[str] = ()) -> "Vocabulary":
        return Vocabulary(self.keywords, tuple(dict.fromkeys((*self.ignores, *extra))))


@dataclass(frozen=True)
class Candidate:
    term: str
    count: int
    source: str = ""

    @property
    def order_key(self) -> tuple[int, str]:
        return (-self.count, self.term)


def discover_candidates(
    corpus: Sequence[str],
    seed_keywords: Sequence[str],
    *,
    top_n: int = 30,
    ignores: Iterable[str] = (),
    semantic: Mapping[str, Sequence[str]] | None = None,
) -> tuple[Candidate, ...]:
    """Frequency/rule candidate discovery; user selection is separate."""
    if top_n < 1:
        raise TagError("top_n 须为正整数")
    seeds = [str(s).strip() for s in seed_keywords if str(s).strip()]
    if not seeds:
        raise TagError("必须提供种子关键词")
    ignore_set = {str(x).strip().casefold() for x in ignores if str(x).strip()}
    counts: dict[str, int] = {}
    for text in corpus:
        lowered = str(text).casefold()
        for seed in seeds:
            if seed.casefold() in lowered:
                for token in _tokens(text):
                    if token.casefold() in ignore_set or token in seeds:
                        continue
                    counts[token] = counts.get(token, 0) + 1
    for owner, terms in (semantic or {}).items():
        for term in terms:
            term = str(term).strip()
            if term and term.casefold() not in ignore_set:
                counts.setdefault(term, 1)
    ordered = sorted((Candidate(t, c) for t, c in counts.items()), key=lambda item: item.order_key)
    return tuple(ordered[:top_n])


def _tokens(text: str) -> list[str]:
    import re

    return [t for t in re.findall(r"[\u4e00-\u9fff]{2,8}|[A-Za-z][A-Za-z0-9_-]{2,}", text)]


def select_keywords(candidates: Sequence[Candidate], *, selected: Iterable[str]) -> tuple[str, ...]:
    """Apply explicit user selection; candidate list is never auto-accepted."""
    chosen = [str(item).strip() for item in selected if str(item).strip()]
    if not chosen:
        raise TagError("必须由用户显式选择关键词")
    known = {candidate.term for candidate in candidates}
    unknown = [term for term in chosen if term not in known]
    if unknown:
        raise TagError("未在候选中选词: " + ", ".join(unknown))
    return tuple(dict.fromkeys(chosen))


def render_vocabulary_block(vocabulary: Vocabulary) -> str:
    """Render the code-fenced keyword appendix block (managed region)."""
    lines = ["### 文档关键词", "```yaml", "keywords:"]
    lines.extend(f"  - {term}" for term in vocabulary.keywords)
    if vocabulary.ignores:
        lines.extend(["ignores:", *(f"  - {term}" for term in vocabulary.ignores)])
    lines.append("```")
    return "\n".join(lines) + "\n"


def _is_fenced_region(text: str, marker: str) -> bool:
    return marker in text


MARKER_BEGIN = "<!-- authoring-tag:begin -->"
MARKER_END = "<!-- authoring-tag:end -->"


def _managed_span(text: str) -> tuple[int, int] | None:
    if MARKER_BEGIN not in text and MARKER_END not in text:
        return None
    if text.count(MARKER_BEGIN) != 1 or text.count(MARKER_END) != 1:
        raise TagError("标记块残缺或重复")
    start = text.index(MARKER_BEGIN)
    end = text.index(MARKER_END) + len(MARKER_END)
    if end < start:
        raise TagError("标记块顺序非法")
    return start, end


def _table_span(text: str, heading: str) -> tuple[int, int] | None:
    marker = f"## {heading}"
    idx = text.find(marker)
    if idx < 0:
        return None
    body_start = text.find("\n", idx)
    if body_start < 0:
        return None
    nxt = text.find("\n## ", body_start)
    return body_start + 1, len(text) if nxt < 0 else nxt + 1


def apply_tag_update(text: str, *, appendices: str = "", excerpt: str | None = None) -> str:
    """Update only the declared managed regions; never touch third column/human text."""
    if MARKER_BEGIN in text or MARKER_END in text:
        span = _managed_span(text)
        assert span is not None
        start, end = span
        block = (appendices or "").rstrip("\n")
        text = f"{text[:start]}{MARKER_BEGIN}\n{block}\n{MARKER_END}{text[end:]}"
    elif appendices:
        text = text.rstrip("\n") + "\n\n" + MARKER_BEGIN + "\n" + appendices.rstrip("\n") + "\n" + MARKER_END + "\n"
    if excerpt is not None:
        span = _table_span(text, "架构摘录")
        if span is None:
            raise TagError("未找到 架构摘录 章节，拒绝写入")
        start, end = span
        text = text[:start] + excerpt.rstrip("\n") + "\n" + text[end:]
    return text


def third_column_intact(before: str, after: str) -> bool:
    """Verify the [A]/[U]/[D] third column was not altered by a tag update."""
    import re

    pat = re.compile(r"^\s*\|[^|]*\|[^|]*\|([^|]*)\|\s*$", re.MULTILINE)

    def third(text: str) -> list[str]:
        return [m.group(1).strip() for m in pat.finditer(text) if not re.fullmatch(r"[\s:-]+", m.group(1))]

    return third(before) == third(after)


def content_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


from . import core as core  # re-export the migrated keyword_tag domain module

__all__ = [
    "Candidate",
    "MARKER_BEGIN",
    "MARKER_END",
    "PERSPECTIVE_ORDER",
    "TagError",
    "Vocabulary",
    "apply_tag_update",
    "content_digest",
    "discover_candidates",
    "render_vocabulary_block",
    "select_keywords",
    "third_column_intact",
    "core",
]
