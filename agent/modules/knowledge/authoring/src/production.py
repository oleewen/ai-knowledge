"""归档、实体与待同步字段的生产链路状态。

本模块只做纯数据转换和校验，不直接写知识文件。
"""
from __future__ import annotations

from typing import Any, Mapping


class ProductionError(ValueError):
    """生产链路记录不满足状态约束。"""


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
    """登记待同步字段；同一实体/章节/字段集合重复登记时保持幂等。"""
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
    """读取当前实体仍待同步的字段，供下游提示和发布门禁使用。"""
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
    """返回会阻断发布或导出的待同步项。范围为空表示全部。"""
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
    """只有实体字段和受影响引用均验收后，才关闭对应待同步项。"""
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


def build_from_archived_chapter(
    chapter_path: str,
    chapter_anchor: str,
    *,
    existing_entity: str | None = None,
    selected: bool = False,
    conflicts_closed: bool = False,
    authorized: bool = False,
) -> dict[str, object]:
    """校验 docs-build 从已归档章节构建实体的最小前置条件。

    返回结构化计划；不写文件。首次实体可省略 existing_entity。
    更新已有实体、未裁决冲突和未授权写入均 fail-closed。
    """
    if not selected:
        raise ProductionError("必须由用户明确选择已归档章节")
    if not chapter_path or "/chapters/" not in f"/{chapter_path}":
        raise ProductionError("实体构建来源必须是已归档 chapters 文件")
    if not chapter_anchor:
        raise ProductionError("缺少切片/章节锚点")
    updating = bool(existing_entity)
    if updating and not conflicts_closed:
        raise ProductionError("已有实体存在未裁决冲突，禁止构建")
    if updating and not authorized:
        raise ProductionError("更新已有实体须取得授权")
    return {
        "entity": existing_entity or "",
        "chapter": chapter_path,
        "chapter_anchor": chapter_anchor,
        "mode": "update" if updating else "create",
        "conflicts_closed": conflicts_closed,
        "authorized": authorized,
    }


def validate_publication(records: list[Mapping[str, Any]], *, entity_scope: list[str] | None = None) -> None:
    """发布/高风险导出前的待同步阻断入口。"""
    blockers = publish_blockers(records, scope_entities=entity_scope)
    if blockers:
        fields = ", ".join(sorted({field for item in blockers for field in item["fields"]}))
        entities = ", ".join(sorted({item["entity_id"] for item in blockers}))
        raise ProductionError(f"发布被待同步字段阻断: {entities} ({fields})")
