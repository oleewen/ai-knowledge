"""Candidate extraction: ingest file/dir/inline, segment, filter, map to a plan.

Extraction only produces candidates and plans; fact verification and write
authorization belong to Governance. Unrelated candidates are preserved when a
hit batch is applied.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence


class ExtractError(ValueError):
    """Source input or filter strategy is invalid."""


@dataclass(frozen=True)
class SourceDocument:
    source_id: str
    path: str
    text: str

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Candidate:
    key: str
    text: str
    source: str
    score: float = 0.0


@dataclass(frozen=True)
class ExtractPlan:
    sources: tuple[SourceDocument, ...]
    candidates: tuple[Candidate, ...]
    strategy: str
    gaps: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy,
            "sources": [{"source_id": s.source_id, "path": s.path, "digest": s.digest} for s in self.sources],
            "candidates": [{"key": c.key, "text": c.text, "source": c.source, "score": c.score} for c in self.candidates],
            "gaps": list(self.gaps),
        }


def _source_id(path: str, text: str) -> str:
    return "src-" + hashlib.sha256((path + "\0" + text).encode("utf-8")).hexdigest()[:32]


def ingest(sources: Iterable[Any]) -> list[SourceDocument]:
    """Accept files, directories (recursive markdown), or inline text."""
    out: list[SourceDocument] = []
    for item in sources:
        if isinstance(item, Mapping):
            text = str(item.get("text") or "")
            path = str(item.get("path") or "inline")
            out.append(SourceDocument(_source_id(path, text), path, text))
        elif isinstance(item, (str, Path)) and Path(item).is_dir():
            for child in sorted(Path(item).rglob("*.md")):
                if child.is_symlink() or not child.is_file():
                    continue
                text = child.read_text(encoding="utf-8")
                path = child.as_posix()
                out.append(SourceDocument(_source_id(path, text), path, text))
        elif isinstance(item, (str, Path)) and Path(item).is_file():
            p = Path(item)
            text = p.read_text(encoding="utf-8")
            out.append(SourceDocument(_source_id(p.as_posix(), text), p.as_posix(), text))
        elif isinstance(item, str):
            out.append(SourceDocument(_source_id("inline", item), "inline", item))
        else:
            raise ExtractError(f"不支持的来源输入: {type(item).__name__}")
    return out


def segment(text: str) -> list[str]:
    """Split before ATX headings, keeping each heading with its section body."""
    parts: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        if re.match(r"^#{1,6} ", line) and current:
            parts.append("\n".join(current).strip())
            current = []
        current.append(line)
    if current:
        parts.append("\n".join(current).strip())
    return [part for part in parts if part]


def extract(
    documents: Sequence[SourceDocument],
    keywords: Sequence[str],
    *,
    strategy: str = "hybrid",
) -> ExtractPlan:
    """Keyword + semantic-hybrid candidate extraction with explicit gaps."""
    if strategy not in {"keyword", "semantic", "hybrid"}:
        raise ExtractError(f"未知提取策略: {strategy}")
    words = [str(word).casefold() for word in keywords if str(word).strip()]
    if not words:
        raise ExtractError("必须提供至少一个筛选关键词（经 Overview 词表）")
    candidates: list[Candidate] = []
    gaps: list[str] = []
    for doc in documents:
        for index, segment_text in enumerate(segment(doc.text)):
            lowered = segment_text.casefold()
            hits = sum(1 for word in words if word in lowered)
            if strategy == "semantic":
                score = 1.0 if hits else 0.0
            elif strategy == "keyword":
                score = float(hits)
            else:
                score = hits + (0.5 if hits else 0.0)
            if score <= 0:
                continue
            key = f"{doc.source_id}#{index}"
            candidates.append(Candidate(key, segment_text, doc.source_id, score))
        if not segment(doc.text):
            gaps.append(f"空来源: {doc.path}")
    return ExtractPlan(tuple(documents), tuple(candidates), strategy, tuple(gaps))


def map_to_target(plan: ExtractPlan, target: str) -> list[dict]:
    """Map candidates to overview/section targets without writing facts."""
    return [
        {"key": c.key, "text": c.text, "source": c.source, "score": c.score, "target": target}
        for c in plan.candidates
    ]


def retain_unrelated(existing: Iterable[Mapping], batch: Iterable[Mapping]) -> list[dict]:
    """Keep existing unrelated candidates when applying a hit batch."""
    batch_keys = {str(item.get("key")) for item in batch}
    return [dict(item) for item in existing if str(item.get("key")) not in batch_keys]


__all__ = [
    "Candidate",
    "ExtractError",
    "ExtractPlan",
    "SourceDocument",
    "extract",
    "ingest",
    "map_to_target",
    "retain_unrelated",
    "segment",
]
