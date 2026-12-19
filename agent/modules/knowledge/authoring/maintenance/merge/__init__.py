"""Merge maintenance: chunk source, compare and resolve, plan, atomic adopt.

Protects unadopted content and never writes the source. Re-checks baseline
before write; structured entities go through Instance; fact changes go through
Governance.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

HEADING_RE = re.compile(r"^(#{2,3})\s+(.+?)\s*$")


class MergeError(ValueError):
    """Merge input, resolution or baseline is invalid."""


@dataclass(frozen=True)
class Chunk:
    heading: str
    level: int
    body: str

    @property
    def text(self) -> str:
        return f"{'#' * self.level} {self.heading}\n\n{self.body.strip()}\n"


@dataclass(frozen=True)
class Resolution:
    index: int
    action: str          # adopt | skip | conflict
    reason: str = ""


@dataclass
class MergePlan:
    source: str
    target: str
    chunks: tuple[Chunk, ...]
    resolutions: tuple[Resolution, ...]

    @property
    def adopted(self) -> tuple[Chunk, ...]:
        return tuple(c for c, r in zip(self.chunks, self.resolutions) if r.action == "adopt")

    @property
    def conflicts(self) -> tuple[Resolution, ...]:
        return tuple(r for r in self.resolutions if r.action == "conflict")


def chunk_document(text: str) -> tuple[Chunk, ...]:
    """Split by each H2/H3 heading into deterministic chunks (H3 stays its own chunk)."""
    chunks: list[Chunk] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = HEADING_RE.match(lines[index])
        if not match:
            index += 1
            continue
        level = len(match.group(1))
        heading = match.group(2).strip()
        body: list[str] = []
        index += 1
        while index < len(lines):
            nxt = HEADING_RE.match(lines[index])
            if nxt:
                break
            body.append(lines[index])
            index += 1
        chunks.append(Chunk(heading, level, "\n".join(body).strip()))
    return tuple(chunks)


def plan_merge(source_text: str, target_text: str, resolutions: Sequence[Resolution]) -> MergePlan:
    chunks = chunk_document(source_text)
    if len(resolutions) != len(chunks):
        raise MergeError("逐项决议必须与分块一一对应")
    for res in resolutions:
        if res.action not in ("adopt", "skip", "conflict"):
            raise MergeError(f"非法决议动作: {res.action}")
    return MergePlan(source="", target="", chunks=chunks, resolutions=tuple(resolutions))


def apply_merge(target_text: str, plan: MergePlan) -> str:
    """Apply only adopted chunks into matching H2 sections; unadopted content untouched."""
    if plan.conflicts:
        raise MergeError("存在未裁决冲突，拒绝写入")
    result = target_text
    for chunk in plan.adopted:
        marker = f"{'#' * chunk.level} {chunk.heading}"
        body = chunk.body.strip()
        if marker in result:
            start = result.index(marker)
            line_end = result.find("\n", start)
            if line_end < 0:
                line_end = len(result)
            nxt_heading = re.search(r"^#{1,3} ", result[line_end + 1:], re.MULTILINE)
            end = line_end + 1 + nxt_heading.start() if nxt_heading else len(result)
            result = result[:line_end + 1] + "\n" + body + "\n\n" + result[end:]
        else:
            result = result.rstrip("\n") + f"\n\n{chunk.text}"
    return result


def build_adoption_source(plan: MergePlan) -> str:
    lines = ["# 合并采纳清单", ""]
    for chunk, res in zip(plan.chunks, plan.resolutions):
        lines.append(f"- [{res.action}] {chunk.heading}")
    return "\n".join(lines) + "\n"


def baseline_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def require_write(*, authorized: bool, baseline_ok: bool, conflict_closed: bool = True) -> None:
    if not authorized:
        raise MergeError("合并写入需要授权")
    if not baseline_ok:
        raise MergeError("基线已变化，拒绝写入")
    if not conflict_closed:
        raise MergeError("存在未闭合冲突，拒绝写入")


__all__ = [
    "Chunk",
    "MergeError",
    "MergePlan",
    "Resolution",
    "apply_merge",
    "baseline_digest",
    "build_adoption_source",
    "chunk_document",
    "plan_merge",
    "require_write",
]
