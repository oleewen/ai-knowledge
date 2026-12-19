"""Revise maintenance: retrieval is read-only and never grants write permission.

Separates intent/classification, relation discovery (read-only), impact, batched
plans and per-batch acceptance. Unclosed inconsistency blocks overall accept.
Non-fact edits (typo/layout/link) can be NOT_APPLICABLE with diff proof.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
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
    return "unknown"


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


def require_search_not_write(*, search_authorized: bool, write_authorized: bool) -> None:
    """Search permission never grants write permission."""
    if search_authorized and not write_authorized:
        raise ReviseError("检索许可不等于写入许可")
    if not write_authorized:
        raise ReviseError("批次写入需要授权")


def apply_replacements(text: str, mapping: Mapping[str, str]) -> str:
    result = text
    for old, new in mapping.items():
        result = result.replace(str(old), str(new))
    return result


def discover_related_files(root, *, pattern: str, files: Sequence[str]) -> tuple[RelatedFile, ...]:
    """Read-only related-file discovery. Hits stay candidates and never grant write."""
    base = Path(root)
    found: list[RelatedFile] = []
    for relative in files:
        path = base / relative
        if not path.is_file() or path.is_symlink():
            continue
        text = path.read_text(encoding="utf-8")
        hits = discover_related(text, pattern=pattern)
        if hits or pattern in text:
            found.append(RelatedFile(str(relative), "backlink", True))
    return tuple(found)


def fact_change_handoff(intent: str, paths: Sequence[str] = ()) -> str | None:
    """Managed fact or unknown-intent knowledge writes hand off to the owning skill."""
    managed = any("knowledge" in Path(path).parts for path in paths)
    if not managed:
        return None
    text = str(intent).strip().lower()
    if "fact" in text or classify(intent) == "unknown":
        return "kn-build"
    return None


__all__ = [
    "Batch",
    "RelatedFile",
    "ReviseError",
    "ReviseIntent",
    "acceptance",
    "apply_batch",
    "apply_replacements",
    "classify",
    "delete_requires_authorization",
    "discover_related",
    "discover_related_files",
    "fact_change_handoff",
    "not_applicable",
    "plan_batches",
    "require_search_not_write",
]
