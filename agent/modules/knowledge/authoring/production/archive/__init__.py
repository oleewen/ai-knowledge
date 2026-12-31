"""Chapter archive: handoff first, then chapter write, then overview settlement.

Data flow (contracts/production-lifecycle.md):
  overview -> archived chapters -> entity
When a structured fact is added/changed, register the pending-sync handoff
BEFORE writing the target chapter; accept the chapter, then settle the
overview delta. Build failure keeps the accepted chapter and the open handoff.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from modules.knowledge.authoring.authoring import handoff as _handoff


class ArchiveError(ValueError):
    """Archive ordering, authorization or settlement is invalid."""


@dataclass
class ArchiveResult:
    chapter: str
    written: bool
    handoff: dict[str, Any] | None
    settled_keys: tuple[str, ...] = ()
    accepted: bool = False


def register_handoff_for_change(
    records: list[dict],
    *,
    entity_id: str,
    chapter: str,
    chapter_anchor: str,
    fields: Sequence[str],
    old: Mapping[str, Any],
    target: Mapping[str, Any],
    basis: str,
    affected_refs: Sequence[str],
    next_action: str,
    acceptance: str,
) -> dict:
    """Register the pending-sync handoff before any chapter write."""
    return _handoff.register_pending_sync(records, {
        "entity_id": entity_id,
        "chapter_anchor": chapter_anchor,
        "fields": list(fields),
        "old": dict(old),
        "target": dict(target),
        "basis": basis,
        "chapter": chapter,
        "entity": entity_id,
        "affected_refs": list(affected_refs),
        "next_action": next_action,
        "acceptance": acceptance,
    })


def archive_chapter(
    *,
    overview_key: str | None = None,
    chapter: str,
    chapter_anchor: str,
    content: str,
    authorized: bool,
    governance_pass: bool,
    baseline_matches: bool = True,
    records: list[dict] | None = None,
    structured_change: bool = False,
    entity_id: str = "",
    fields: Sequence[str] = (),
    old: Mapping[str, Any] | None = None,
    target: Mapping[str, Any] | None = None,
    basis: str = "",
    affected_refs: Sequence[str] = (),
    write_chapter,
    apply_overview=None,
    chapter_accepted: bool | None = None,
) -> ArchiveResult:
    """Archive one chapter with the required ordering and zero-write guards.

    ``write_chapter(chapter, content) -> bool`` performs the atomic local write;
    it is only called after authorization, governance PASS, unchanged baseline,
    and (for structured changes) handoff registration.
    Direct writes retain their existing success result. Settlement via the
    legacy callback requires explicit chapter acceptance. Linked rows must
    use the batch plan with selected originals instead of this key callback.
    """
    if not authorized:
        raise ArchiveError("归档需要写入授权")
    if not governance_pass:
        raise ArchiveError("未闭合冲突或未核实来源不得归档")
    if not baseline_matches:
        raise ArchiveError("基线已变化，拒绝写入")
    if not chapter or not chapter_anchor:
        raise ArchiveError("缺少目标章节或锚点")
    if apply_overview is not None and overview_key and "#" in overview_key:
        from modules.knowledge.authoring.authoring import overview as _overview

        if _overview.location(overview_key)[0].endswith(".md"):
            raise ArchiveError("链接表须按原文快照结清，不能只提供链接")
    handoff_record = None
    if structured_change:
        if records is None or not entity_id or not fields:
            raise ArchiveError("结构化事实变化须先登记交接（实体与字段）")
        handoff_record = register_handoff_for_change(
            records,
            entity_id=entity_id,
            chapter=chapter,
            chapter_anchor=chapter_anchor,
            fields=fields,
            old=old or {},
            target=target or {},
            basis=basis,
            affected_refs=affected_refs,
            next_action="docs-build 更新实体与引用",
            acceptance="章节、实体、受影响引用核验通过",
        )
    written = bool(write_chapter(chapter, content))
    if chapter_accepted is None:
        chapter_accepted = apply_overview is None
    result = ArchiveResult(chapter=chapter, written=written, handoff=handoff_record,
                           accepted=written and chapter_accepted)
    if result.accepted and overview_key and apply_overview is not None:
        apply_overview(overview_key)
        result.settled_keys = (overview_key,)
    return result


def settle_after_acceptance(
    table,
    keys: Sequence[str],
    *,
    chapter_accepted: bool,
):
    """Settle overview keys only after the chapter passed acceptance."""
    from modules.knowledge.authoring.authoring import overview as _overview

    if not chapter_accepted:
        raise ArchiveError("章节未验收，不能结清 overview 要点")
    counts = Counter(item.key for item in table.items)
    if any(counts[key] != 1 for key in keys):
        raise ArchiveError("overview 要点缺失或重名，不能按键结清")
    return _overview.settle(table, keys, verified=True)


def retry_settlement(table, keys: Sequence[str], *, chapter_accepted: bool):
    """Retry only settlement; never re-write an already accepted chapter."""
    return settle_after_acceptance(table, keys, chapter_accepted=chapter_accepted)


def handoff_status(records: Sequence[Mapping[str, Any]], *, build_available: bool = False) -> dict[str, Any]:
    """Archive never starts Build. Missing Build keeps the handoff open."""
    open_records = list(records or ())
    return {
        "open": bool(open_records),
        "started_build": False,
        "build_available": bool(build_available),
        "next_action": "handoff" if open_records else "none",
        "records": open_records,
    }


__all__ = [
    "ArchiveError",
    "ArchiveResult",
    "archive_chapter",
    "handoff_status",
    "register_handoff_for_change",
    "retry_settlement",
    "settle_after_acceptance",
]
