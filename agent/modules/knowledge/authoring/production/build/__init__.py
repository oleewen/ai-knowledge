"""Entity build: archived chapters -> structured entities + navigation.

Supports three starts: consume a verified handoff plan, build from a
user-selected archived chapter, or a directed maintenance request. First
entity creation does not require pre-existing entity; updates require closed
conflicts and authorization; retract/delete requires explicit authorization.
Navigation updates go through Indexing Navigation/Blocks and never advance the
scan baseline.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import application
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


def delete_entity(
    root,
    relative: str,
    *,
    dependencies_verified: bool,
    delete_authorized: bool,
) -> dict[str, Any]:
    """Delete an entity after dependency verification and explicit authorization."""
    delete_requires_authorization(
        dependencies_verified=dependencies_verified,
        delete_authorized=delete_authorized,
    )
    root = Path(root)
    if not relative:
        raise ProductionError("删除目标路径缺失")
    target = root / relative
    if target.exists():
        target.unlink()
    return {
        "path": relative,
        "deleted": True,
        "advances_scan_baseline": False,
    }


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


def retract_requires_authorization(*, retract_authorized: bool) -> None:
    """Retract is distinct from delete and needs its own authorization."""
    if not retract_authorized:
        raise ProductionError("撤回实体需要专项授权")


_RETRACT_MARK = "<!-- kn-build:retracted -->"
_RETRACT_NOTE = "\n\n" + _RETRACT_MARK + "\n> 已撤回\n"


def retract_entity(root, relative: str, *, retract_authorized: bool) -> dict[str, Any]:
    """Retract an entity through Instance preview/apply. Keeps the file; never deletes."""
    retract_requires_authorization(retract_authorized=retract_authorized)
    from modules.knowledge.instance import document

    root = Path(root)
    if not relative:
        raise ProductionError("撤回目标路径缺失")
    target = root / relative
    if not target.is_file():
        raise ProductionError(f"撤回目标不存在: {relative}")
    snapshot_state, raw = document.snapshot(root, relative)
    text = raw.decode("utf-8")
    if _RETRACT_MARK in text:
        raise ProductionError("实体已撤回")
    raw_len = len(raw)
    preview = document.preview_body(text, raw_len, raw_len, _RETRACT_NOTE)
    document.apply_preview(root, relative, preview, snapshot_state)
    return {
        "path": relative,
        "retracted": True,
        "deleted": False,
        "written": True,
        "advances_scan_baseline": False,
    }


def _approval(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _file_digest(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_entity_identity(relative: str, content: str) -> None:
    from modules.knowledge.instance import document

    try:
        fields = document.view(content).fields
    except document.DocumentError as exc:
        raise ProductionError(f"实体身份无法解析: {exc}") from exc
    entity_id = str(fields.get("id") or "").strip()
    if entity_id and entity_id not in Path(relative).name and entity_id not in relative:
        raise ProductionError(f"实体身份与路径不一致: {entity_id} vs {relative}")
    for raw in re_links(content):
        if raw.startswith(("http://", "https://", "mailto:", "#")):
            continue
        # Reference targets are checked at apply time against the knowledge root.


def re_links(content: str) -> list[str]:
    import re

    return [item.strip().split()[0].strip("<>") for item in re.findall(r"\]\(([^)]+)\)", content)]


def _check_references(root: Path, relative: str, content: str) -> None:
    target = Path(root) / relative
    for link in re_links(content):
        if not link or link.startswith(("http://", "https://", "mailto:", "#")):
            continue
        candidate = (target.parent / link.split("#", 1)[0]).resolve()
        if not candidate.exists() and not (Path(root) / link.split("#", 1)[0]).exists():
            raise ProductionError(f"引用不存在: {link}")


def preview_entity_write(
    root,
    relative: str,
    *,
    content: str,
    authorized: bool = False,
    conflicts_closed: bool = False,
    existing: bool | None = None,
    governance_pass: bool = False,
) -> dict[str, Any]:
    """Preview an entity write. Does not persist and never advances the scan baseline."""
    root = Path(root)
    target = root / relative
    is_existing = target.is_file() or bool(existing)
    if is_existing and not conflicts_closed:
        raise ProductionError("已有实体存在未裁决冲突，禁止构建")
    if is_existing and not authorized:
        raise ProductionError("更新已有实体须取得授权")
    if not authorized:
        raise ProductionError("实体写入须取得授权")
    if not governance_pass:
        raise ProductionError("实体写入须治理通过")
    _verify_entity_identity(relative, content)
    baseline = _file_digest(target)
    plan = {
        "root": str(root),
        "path": relative,
        "content": content,
        "existing": is_existing,
        "authorized": authorized,
        "conflicts_closed": conflicts_closed,
        "governance_pass": governance_pass,
        "baseline": baseline,
        "advances_scan_baseline": False,
    }
    plan["approval"] = _approval({k: plan[k] for k in plan if k != "approval"})
    return plan


def apply_entity_write(root, plan: Mapping[str, Any], *, approve: str) -> dict[str, Any]:
    """Write the previewed entity through Instance snapshot/apply. Baseline stays put."""
    from modules.knowledge.instance import document

    if approve != plan.get("approval"):
        raise ProductionError("批准摘要失配")
    if not plan.get("governance_pass"):
        raise ProductionError("实体写入须治理通过")
    root = Path(root)
    relative = str(plan["path"])
    target = root / relative
    content = str(plan["content"])
    _verify_entity_identity(relative, content)
    current = _file_digest(target)
    if current != str(plan.get("baseline") or ""):
        raise ProductionError("基线已变化，拒绝写入")
    _check_references(root, relative, content)
    encoded = content.encode("utf-8")
    if target.is_file():
        snapshot_state, raw = document.snapshot(root, relative)
        text = raw.decode("utf-8")
        preview = document.preview_body(text, 0, len(raw), content)
        if preview.changed:
            document.apply_preview(root, relative, preview, snapshot_state)
    else:
        document.create(root, relative, encoded)
    return {
        "path": relative,
        "written": True,
        "via_instance": True,
        "advances_scan_baseline": False,
    }


__all__ = [
    "application",
    "BuildError",
    "BuildState",
    "ProductionError",
    "apply_entity_write",
    "build_from_archived_chapter",
    "delete_entity",
    "delete_requires_authorization",
    "navigation_contribution",
    "preview_entity_write",
    "retract_entity",
    "retract_requires_authorization",
    "resume_build",
]
