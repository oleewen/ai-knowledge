"""Minimal change handoff: immutable plan, pending-sync records and release gate.

Extracted from authoring/src/production.py. No permanent evidence store and no
flow state written into entity bodies or metadata: pending-sync records are a
process-stage ledger consumed by Archive/Build and the publish gate.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence


class HandoffError(ValueError):
    """Handoff record is malformed or violates a lifecycle constraint."""


class ProductionError(HandoffError):
    """Backward-compatible name for the production lifecycle error."""


@dataclass(frozen=True)
class ChangePlan:
    """Immutable minimal change plan shared by preview and execution."""

    origin: str
    action: str
    scope: tuple[str, ...]
    baseline: tuple[tuple[str, str], ...]
    changes: tuple[dict[str, Any], ...] = ()
    preconditions: tuple[str, ...] = ()
    acceptance: tuple[str, ...] = ()
    recovery: str = "revise-plan"
    format_version: str = "1"

    @property
    def plan_id(self) -> str:
        payload = json.dumps({
            "origin": self.origin, "action": self.action, "scope": list(self.scope),
            "baseline": [list(item) for item in self.baseline],
            "changes": [dict(item) for item in self.changes],
            "preconditions": list(self.preconditions),
            "acceptance": list(self.acceptance),
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return "plan-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def baseline_matches(baseline: Mapping[str, str], current: Mapping[str, str]) -> bool:
    """True when every path in the baseline still has the same digest."""
    return all(current.get(path) == digest for path, digest in baseline.items())


class PendingSync:
    def __init__(self, *, entity_id, chapter_anchor, fields, old, target, basis, chapter, entity, affected_refs, next_action, acceptance):
        self.entity_id = entity_id
        self.chapter_anchor = chapter_anchor
        self.fields = tuple(fields)
        self.old = old if isinstance(old, dict) else dict(old)
        self.target = target if isinstance(target, dict) else dict(target)
        self.basis = basis
        self.chapter = chapter
        self.entity = entity
        self.affected_refs = tuple(affected_refs)
        self.next_action = next_action
        self.acceptance = acceptance

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "PendingSync":
        required = (
            "entity_id", "chapter_anchor", "fields", "basis", "chapter",
            "entity", "affected_refs", "next_action", "acceptance",
        )
        missing = [name for name in required if not record.get(name)]
        if missing:
            raise ProductionError(f"待同步记录缺少字段: {', '.join(missing)}")
        fields = record["fields"]
        if not isinstance(fields, (list, tuple)) or not fields or not all(isinstance(x, str) and x for x in fields):
            raise ProductionError("待同步 fields 必须是非空字符串列表")
        affected = record["affected_refs"]
        if not isinstance(affected, (list, tuple)) or not affected or not all(isinstance(x, str) and x for x in affected):
            raise ProductionError("待同步 affected_refs 必须是非空字符串列表")
        old = record.get("old") or {}
        target = record.get("target") or {}
        if not isinstance(old, Mapping) or not isinstance(target, Mapping):
            raise ProductionError("待同步 old/target 必须是映射")
        return cls(
            entity_id=str(record["entity_id"]),
            chapter_anchor=str(record["chapter_anchor"]),
            fields=tuple(fields),
            old=dict(old),
            target=dict(target),
            basis=str(record["basis"]),
            chapter=str(record["chapter"]),
            entity=str(record["entity"]),
            affected_refs=tuple(affected),
            next_action=str(record["next_action"]),
            acceptance=str(record["acceptance"]),
        )


def register_pending_sync(records: list[dict], record: Mapping[str, Any]) -> dict:
    """Register pending-sync fields; identical entity/chapter/fields is idempotent."""
    pending = PendingSync.from_record(record)
    key = (pending.entity_id, pending.chapter_anchor, pending.fields)
    for existing in records:
        item = PendingSync.from_record(existing)
        if (item.entity_id, item.chapter_anchor, item.fields) == key:
            return existing
    stored = {
        "entity_id": pending.entity_id,
        "chapter_anchor": pending.chapter_anchor,
        "fields": list(pending.fields),
        "old": dict(pending.old),
        "target": dict(pending.target),
        "basis": pending.basis,
        "chapter": pending.chapter,
        "entity": pending.entity,
        "affected_refs": list(pending.affected_refs),
        "next_action": pending.next_action,
        "acceptance": pending.acceptance,
    }
    records.append(stored)
    return stored


def pending_fields_for_entity(records: list[Mapping[str, Any]], entity_id: str) -> list[str]:
    """Fields still pending sync for one entity (downstream read hint / publish gate)."""
    result: list[str] = []
    for raw in records:
        pending = PendingSync.from_record(raw)
        if pending.entity_id == entity_id:
            for field in pending.fields:
                if field not in result:
                    result.append(field)
    return result


def publish_blockers(
    records: list[Mapping[str, Any]],
    *,
    scope_entities: list[str] | None = None,
    scope_chapters: list[str] | None = None,
) -> list[dict]:
    """Pending-sync items that block publication/export in scope; empty scope means all."""
    entities = set(scope_entities or [])
    chapters = set(scope_chapters or [])
    blockers: list[dict] = []
    for raw in records:
        pending = PendingSync.from_record(raw)
        in_scope = (not entities and not chapters) or pending.entity_id in entities or pending.chapter in chapters
        if not in_scope:
            continue
        blockers.append({
            "entity_id": pending.entity_id,
            "chapter_anchor": pending.chapter_anchor,
            "fields": list(pending.fields),
            "chapter": pending.chapter,
            "entity": pending.entity,
            "affected_refs": list(pending.affected_refs),
            "next_action": pending.next_action,
        })
    return blockers


def close_pending_sync(
    records: list[dict],
    *,
    entity_id: str,
    chapter_anchor: str,
    verified_fields: list[str],
    verified_references: bool,
) -> list[dict]:
    """Close the pending item only after the entity fields and references are verified."""
    remaining: list[dict] = []
    for raw in records:
        pending = PendingSync.from_record(raw)
        if pending.entity_id != entity_id or pending.chapter_anchor != chapter_anchor:
            remaining.append(raw)
            continue
        fields = set(verified_fields)
        if not verified_references or not set(pending.fields).issubset(fields):
            remaining.append(raw)
    return remaining


def validate_publication(records: list[Mapping[str, Any]], *, entity_scope: list[str] | None = None) -> None:
    """Publish/high-risk export gate blocked by pending-sync items in scope."""
    blockers = publish_blockers(records, scope_entities=entity_scope)
    if blockers:
        fields = ", ".join(sorted({field for item in blockers for field in item["fields"]}))
        entities = ", ".join(sorted({item["entity_id"] for item in blockers}))
        raise ProductionError(f"发布被待同步字段阻断: {entities} ({fields})")


__all__ = [
    "ChangePlan",
    "HandoffError",
    "PendingSync",
    "ProductionError",
    "baseline_matches",
    "close_pending_sync",
    "pending_fields_for_entity",
    "publish_blockers",
    "register_pending_sync",
    "validate_publication",
]
