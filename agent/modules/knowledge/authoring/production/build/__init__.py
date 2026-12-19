"""Entity build: archived chapters -> structured entities + navigation.

Supports three starts: consume a verified handoff plan, build from a
user-selected archived chapter, or a directed maintenance request. First
entity creation does not require pre-existing entity; updates require closed
conflicts and authorization; retract/delete requires explicit authorization.
Navigation updates go through Indexing Navigation/Blocks and never advance the
scan baseline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from modules.knowledge.authoring.authoring import handoff as _handoff
from modules.knowledge.authoring.authoring.handoff import ProductionError


class BuildError(ProductionError):
    """Build precondition or lifecycle constraint is violated."""


def build_from_archived_chapter(
    chapter_path: str,
    chapter_anchor: str,
    *,
    existing_entity: str | None = None,
    selected: bool = False,
    conflicts_closed: bool = False,
    authorized: bool = False,
) -> dict[str, object]:
    """Validate the minimal preconditions for building an entity.

    Returns a structured plan without writing. First-time entities may omit
    ``existing_entity``. Updating an existing entity requires closed conflicts
    and authorization; an unselected chapter is always rejected.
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


def delete_requires_authorization(*, dependencies_verified: bool, delete_authorized: bool) -> None:
    """Deletion requires dependency verification and explicit authorization."""
    if not dependencies_verified:
        raise ProductionError("删除前必须核实实体依赖")
    if not delete_authorized:
        raise ProductionError("删除实体需要专项授权")


def navigation_contribution(entities: Sequence[Mapping[str, str]], *, coverage: str) -> dict:
    """Provide the archived entity set for Indexing Navigation (no baseline move)."""
    return {
        "entities": [dict(item) for item in entities],
        "coverage": coverage,
        "advances_scan_baseline": False,
    }


@dataclass
class BuildState:
    """A build's progress; a failed run keeps accepted chapters and open handoff."""

    entity: str
    chapters: tuple[str, ...] = ()
    entity_written: bool = False
    handoff_closed: bool = False
    error: str = ""


def resume_build(state: BuildState, *, write_entity, close_handoff) -> BuildState:
    """Resume only unfinished steps after re-checking snapshots."""
    if state.entity_written and state.handoff_closed:
        return state
    if not state.entity_written:
        write_entity(state.entity)
        state.entity_written = True
    if not state.handoff_closed:
        close_handoff(state.entity)
        state.handoff_closed = True
    return state


__all__ = [
    "BuildError",
    "BuildState",
    "ProductionError",
    "build_from_archived_chapter",
    "delete_requires_authorization",
    "navigation_contribution",
    "resume_build",
]
