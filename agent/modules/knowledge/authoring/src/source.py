"""来源可否进入归档或构建。

记录只读 ``status`` 与 ``entity``。返回值只有 ``candidate``、``archived``、``blocked``。
候选且缺实体时把缺口写在记录的 ``gaps`` 字段，返回值仍是状态字符串。
"""
from __future__ import annotations

from collections.abc import Mapping


def _entity_missing(record: Mapping) -> bool:
    if "entity" not in record:
        return True
    entity = record.get("entity")
    if entity is None or entity == "":
        return True
    if isinstance(entity, Mapping):
        return not entity.get("id")
    return not entity


def _record_gap(record: Mapping, gap: str) -> None:
    current = record.get("gaps")
    gaps = list(current) if isinstance(current, list) else []
    if gap not in gaps:
        gaps.append(gap)
    try:
        record["gaps"] = gaps  # type: ignore[index]
    except TypeError:
        return


def classify_source(record) -> str:
    """返回 ``candidate``、``archived`` 或 ``blocked``。

    已归档一律 ``archived``。候选且已有实体为 ``candidate``。
    只有候选且缺实体时为 ``blocked``，并在记录 ``gaps`` 中列出 ``entity``。
    """
    if not isinstance(record, Mapping):
        raise TypeError("record 须为可读记录")
    status = record.get("status")
    if status == "archived":
        return "archived"
    if status != "candidate":
        raise ValueError(f"无法分类的来源状态: {status!r}")
    if _entity_missing(record):
        _record_gap(record, "entity")
        return "blocked"
    return "candidate"
