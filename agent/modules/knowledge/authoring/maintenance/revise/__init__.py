"""Revise maintenance: retrieval is read-only and never grants write permission.

Separates intent/classification, relation discovery (read-only), impact, batched
plans and per-batch acceptance. Unclosed inconsistency blocks overall accept.
Non-fact edits (typo/layout/link) can be NOT_APPLICABLE with diff proof.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence


class ReviseError(ValueError):
    """Revision plan, authorization or acceptance is invalid."""


@dataclass(frozen=True)
class ReviseIntent:
    kind: str            # term | fact | structure | typo | link
    scope: tuple[str, ...]
    diff_proof: str = ""


@dataclass(frozen=True)
class RelatedFile:
    path: str
    reason: str          # link | backlink | sibling
    read_only: bool = True


@dataclass
class Batch:
    name: str
    changes: dict[str, dict[str, str]]   # path -> {old: new}
    authorized: bool = False
    verified: bool = False
    used: tuple[str, ...] = ()

    def apply_to(self) -> None:
        """Mark changes as applied (caller applies them to storage)."""
        self.verified = False


def classify(intent: str) -> str:
    text = str(intent).strip().lower()
    for kind in ("typo", "link", "term", "structure", "fact"):
        if kind in text:
            return kind
    return "fact"


def discover_related(text: str, *, pattern: str) -> tuple[RelatedFile, ...]:
    """Read-only discovery; never writes and never grants permission."""
    found: list[RelatedFile] = []
    for match in re.finditer(re.escape(pattern), text):
        line = text.count("\n", 0, match.start()) + 1
        found.append(RelatedFile(f"line:{line}", "backlink", True))
    return tuple(found)


def plan_batches(intent: ReviseIntent, changes: Mapping[str, Mapping[str, str]]) -> tuple[Batch, ...]:
    files = dict(changes)
    main = [p for p in files if p in intent.scope]
    related = [p for p in files if p not in intent.scope]
    batches: list[Batch] = []
    if main:
        batches.append(Batch("main", {p: dict(files[p]) for p in main}))
    if related:
        batches.append(Batch("related", {p: dict(files[p]) for p in related}))
    return tuple(batches)


def apply_batch(batch: Batch, *, authorized: bool, governed: bool, baseline_ok: bool) -> None:
    if not authorized:
        raise ReviseError("批次写入需要授权")
    if not governed:
        raise ReviseError("事实类修订未通过治理门禁")
    if not baseline_ok:
        raise ReviseError("批次基线已变化")
    batch.verified = True


def acceptance(batches: Sequence[Batch], *, open_inconsistencies: Sequence[str] = ()) -> bool:
    """Overall acceptance requires every batch verified and no open inconsistency."""
    if open_inconsistencies:
        return False
    return all(batch.verified for batch in batches)


def delete_requires_authorization(*, delete_authorized: bool, dependencies_verified: bool = True) -> None:
    """Deleting content requires explicit deletion authorization (and dependency check)."""
    if not dependencies_verified:
        raise ReviseError("删除前必须核实依赖")
    if not delete_authorized:
        raise ReviseError("删除前缺少专项授权")


def not_applicable(intent: ReviseIntent) -> bool:
    """Only non-fact edits with diff proof can be NOT_APPLICABLE."""
    return intent.kind in ("typo", "layout", "link") and bool(intent.diff_proof.strip())


__all__ = [
    "Batch",
    "RelatedFile",
    "ReviseError",
    "ReviseIntent",
    "acceptance",
    "apply_batch",
    "classify",
    "delete_requires_authorization",
    "discover_related",
    "not_applicable",
    "plan_batches",
]
