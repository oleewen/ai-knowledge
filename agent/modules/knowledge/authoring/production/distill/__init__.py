"""Layered distillation: application -> system -> business -> enterprise, offline.

Reads Federation-declared attribution scope only; full comparison replaces
only clearly attributed candidates in scope and preserves other sources.
Incomplete coverage is reported as a gap and only unrelated verified changes
may be written.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

LAYERS = ("application", "system", "business", "enterprise")
EDGE = {"system": "application", "business": "system", "enterprise": "business"}


class DistillError(ValueError):
    """Layer edge, attribution scope or coverage input is invalid."""


@dataclass(frozen=True)
class DistillCandidate:
    key: str
    text: str
    source_layer: str
    owner: str = ""
    digest: str = ""

    def __post_init__(self):
        if not self.digest:
            object.__setattr__(self, "digest", hashlib.sha256(self.text.encode("utf-8")).hexdigest())


@dataclass(frozen=True)
class DistillPlan:
    target_layer: str
    source_layer: str
    scope: tuple[str, ...]
    replace_keys: tuple[str, ...]
    preserved_keys: tuple[str, ...]
    gaps: tuple[str, ...] = ()

    @property
    def writable(self) -> bool:
        return not self.gaps


def validate_edge(target_layer: str, source_layer: str) -> None:
    if target_layer not in EDGE:
        raise DistillError(f"仅支持 system/business/enterprise 蒸馏目标层: {target_layer!r}")
    if EDGE[target_layer] != source_layer:
        raise DistillError(f"层边只允许 {EDGE[target_layer]} -> {target_layer}")


def compare(
    target_layer: str,
    source_layer: str,
    candidates: Sequence[DistillCandidate],
    existing: Mapping[str, DistillCandidate],
    *,
    scope: set[str],
    readable: bool = True,
) -> DistillPlan:
    """Full comparison: replace only in-scope attributed candidates."""
    validate_edge(target_layer, source_layer)
    gaps: list[str] = []
    if not readable:
        gaps.append("归属范围不可读或覆盖不完整")
    replace_keys: list[str] = []
    preserved: list[str] = []
    for candidate in candidates:
        if candidate.source_layer != source_layer:
            raise DistillError(f"候选层 {candidate.source_layer} 与源层 {source_layer} 不符")
        if candidate.owner in scope:
            replace_keys.append(candidate.key)
        else:
            preserved.append(candidate.key)
    for key in existing:
        if key not in replace_keys:
            preserved.append(key)
    return DistillPlan(
        target_layer=target_layer,
        source_layer=source_layer,
        scope=tuple(sorted(scope)),
        replace_keys=tuple(sorted(set(replace_keys))),
        preserved_keys=tuple(sorted(set(preserved))),
        gaps=tuple(gaps),
    )


def distill_gaps(plan: DistillPlan) -> tuple[str, ...]:
    return plan.gaps


def attribution_scope(doc) -> dict:
    """Read Federation ownership. Consumption registrations do not participate."""
    from pathlib import Path

    from modules.knowledge.federation.manifest import read as read_manifest

    root = Path(doc)
    path = root / "knowledge-links.yaml"
    try:
        entries = read_manifest(path)
    except (OSError, ValueError) as exc:
        return {"owners": [], "readable": False, "gaps": [str(exc)]}
    owners = [str(item.get("name")) for item in entries if item.get("type") == "child" and item.get("name")]
    return {"owners": owners, "readable": True, "gaps": []}


__all__ = [
    "DistillCandidate",
    "DistillError",
    "DistillPlan",
    "EDGE",
    "LAYERS",
    "attribution_scope",
    "compare",
    "distill_gaps",
    "validate_edge",
]
