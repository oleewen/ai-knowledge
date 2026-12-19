"""Fact governance: source classification and the write-fact conflict gate.

The gate follows ``contracts/write-as-fact.md``:
- every write of knowledge/** submits candidate facts;
- HARD / SEMANTIC / POSSIBLE conflicts must be closed, sources/targets
  re-read unchanged, and PASS + current write authorization obtained;
- ``NOT_APPLICABLE`` is allowed only for non-fact edits with diff proof and a
  reason; ``CONFLICT``/``UNVERIFIED`` never permit a write.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

LEVELS = ("HARD", "SEMANTIC", "POSSIBLE")
RESULTS = ("PASS", "CONFLICT", "UNVERIFIED", "NOT_APPLICABLE")
ACTIONS = ("update_existing", "limit_scope", "reject_candidate", "governance_decision", "none")


class GovernanceError(ValueError):
    """The gate record is malformed or violated."""


# --- source classification (moved from authoring/src/source.py) ---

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
    """Return ``candidate``, ``archived`` or ``blocked``.

    Archived always stays archived. A candidate with an entity stays a
    candidate; only a candidate missing an entity is blocked and records the
    ``entity`` gap.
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


# --- conflict gate ---

@dataclass(frozen=True)
class Conflict:
    level: str          # HARD | SEMANTIC | POSSIBLE
    status: str         # OPEN | CLOSED
    item: str
    evidence: str = ""
    resolution: str = "none"


@dataclass
class GateRecord:
    """The ``facts.conflict_check`` record required before any fact write."""

    result: str = "UNVERIFIED"
    reason: str = ""
    scan_scope: Mapping[str, Sequence[str]] = field(default_factory=dict)
    conflicts: tuple[Conflict, ...] = ()
    resolution: str = "none"
    source_snapshots: tuple[tuple[str, str], ...] = ()
    target_snapshots: tuple[tuple[str, str], ...] = ()
    write_authorization: str = ""
    unreadable_scope: tuple[str, ...] = ()
    diff_proof: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "result": self.result,
            "reason": self.reason,
            "scan_scope": {level: list(self.scan_scope.get(level, ())) for level in LEVELS},
            "conflicts": [
                {"level": item.level, "status": item.status, "item": item.item, "evidence": item.evidence}
                for item in self.conflicts
            ],
            "resolution": self.resolution,
            "source_snapshots": [{"path": p, "sha256": h} for p, h in self.source_snapshots],
            "target_snapshots": [{"path": p, "sha256": h} for p, h in self.target_snapshots],
            "write_authorization": self.write_authorization,
        }


def evaluate_gate(
    *,
    conflicts: Iterable[Conflict] = (),
    scan_scope: Mapping[str, Sequence[str]] | None = None,
    sources: Sequence[tuple[str, str]] = (),
    targets: Sequence[tuple[str, str]] = (),
    authorization: str = "",
    unreadable_scope: Sequence[str] = (),
    source_changed: bool = False,
    target_changed: bool = False,
    non_fact_edit: bool = False,
    diff_proof: str = "",
    reason: str = "",
) -> GateRecord:
    """Compute the gate result; never returns PASS without scope/snapshots."""
    conflicts = tuple(conflicts)
    scope = {level: tuple(scan_scope.get(level, ())) if scan_scope else () for level in LEVELS}
    if unreadable_scope or source_changed or target_changed:
        return GateRecord(
            result="UNVERIFIED",
            reason=reason or "相关范围不可读、快照变化或覆盖不完整",
            scan_scope=scope,
            conflicts=conflicts,
            source_snapshots=tuple(sources),
            target_snapshots=tuple(targets),
            write_authorization=authorization,
            unreadable_scope=tuple(unreadable_scope),
        )
    open_conflicts = [item for item in conflicts if item.status != "CLOSED"]
    if open_conflicts:
        return GateRecord(
            result="CONFLICT",
            reason=reason or "存在未闭合冲突",
            scan_scope=scope,
            conflicts=conflicts,
            resolution="none",
            source_snapshots=tuple(sources),
            target_snapshots=tuple(targets),
            write_authorization=authorization,
        )
    if non_fact_edit:
        if not diff_proof.strip():
            raise GovernanceError("NOT_APPLICABLE 须提供 diff 证明")
        return GateRecord(
            result="NOT_APPLICABLE",
            reason=reason or "非事实修正（排版/错字/链接/格式）",
            scan_scope=scope,
            conflicts=conflicts,
            resolution="none",
            source_snapshots=tuple(sources),
            target_snapshots=tuple(targets),
            write_authorization=authorization,
            diff_proof=diff_proof,
        )
    missing = [
        name for name, value in (
            ("scan_scope", any(scope[level] for level in LEVELS)),
            ("source_snapshots", bool(sources)),
            ("target_snapshots", bool(targets)),
            ("write_authorization", bool(authorization.strip())),
        ) if not value
    ]
    if missing:
        return GateRecord(
            result="UNVERIFIED",
            reason="PASS 需完整 scan_scope、快照与写入授权；缺少: " + ", ".join(missing),
            scan_scope=scope,
            conflicts=conflicts,
            source_snapshots=tuple(sources),
            target_snapshots=tuple(targets),
            write_authorization=authorization,
        )
    return GateRecord(
        result="PASS",
        reason=reason or "冲突已闭合且快照与授权有效",
        scan_scope=scope,
        conflicts=conflicts,
        resolution="none",
        source_snapshots=tuple(sources),
        target_snapshots=tuple(targets),
        write_authorization=authorization,
    )


def can_write(record: GateRecord) -> bool:
    """PASS (with authorization) or NOT_APPLICABLE (with diff proof) permits a write."""
    if record.result == "PASS":
        return bool(record.write_authorization.strip())
    if record.result == "NOT_APPLICABLE":
        return bool(record.diff_proof.strip()) and bool(record.write_authorization.strip())
    return False


def require_write(record: GateRecord) -> None:
    if not can_write(record):
        raise GovernanceError(f"写入门禁未通过: {record.result} ({record.reason})")


def validate_gate_record(data: Mapping[str, Any]) -> GateRecord:
    """Validate a persisted ``facts.conflict_check`` mapping."""
    result = str(data.get("result") or "")
    if result not in RESULTS:
        raise GovernanceError(f"非法 conflict_check.result: {result!r}")
    conflicts = tuple(
        Conflict(
            level=str(item.get("level") or ""),
            status=str(item.get("status") or ""),
            item=str(item.get("item") or ""),
            evidence=str(item.get("evidence") or ""),
            resolution=str(item.get("resolution") or "none"),
        )
        for item in data.get("conflicts") or ()
    )
    for item in conflicts:
        if item.level not in LEVELS:
            raise GovernanceError(f"非法冲突级别: {item.level!r}")
        if item.status not in ("OPEN", "CLOSED"):
            raise GovernanceError(f"非法冲突状态: {item.status!r}")
    resolution = str(data.get("resolution") or "none")
    if resolution not in ACTIONS:
        raise GovernanceError(f"非法裁决动作: {resolution!r}")
    scope = data.get("scan_scope") or {}
    return GateRecord(
        result=result,
        reason=str(data.get("reason") or ""),
        scan_scope={level: tuple(str(x) for x in (scope.get(level) or ())) for level in LEVELS},
        conflicts=conflicts,
        resolution=resolution,
        source_snapshots=tuple((str(x.get("path")), str(x.get("sha256"))) for x in data.get("source_snapshots") or ()),
        target_snapshots=tuple((str(x.get("path")), str(x.get("sha256"))) for x in data.get("target_snapshots") or ()),
        write_authorization=str(data.get("write_authorization") or ""),
    )


def review_knowledge(root, *, scope: str = "facts") -> dict[str, Any]:
    """Read-only fact review. Reports issues without executing changes."""
    from pathlib import Path

    root = Path(root)
    issues: list[dict[str, str]] = []
    knowledge = root / "knowledge"
    scanned: list[str] = []
    if knowledge.is_dir():
        for path in sorted(knowledge.rglob("*.md")):
            if path.is_symlink() or not path.is_file():
                continue
            scanned.append(path.relative_to(root).as_posix())
            text = path.read_text(encoding="utf-8")
            if not text.strip():
                issues.append({"item": path.relative_to(root).as_posix(), "issue": "空文件", "basis": "source"})
    elif (root / "INDEX-GUIDE.md").is_file() or any(root.glob("*.md")):
        scanned.append(".")
    return {
        "writes": False,
        "scope": scope,
        "issues": issues,
        "basis": ["governance", f"scanned:{len(scanned)}"],
        "impact": [item["item"] for item in issues],
        "suggestions": ["先裁决冲突并补齐来源，再授权写入"] if issues else [],
        "gaps": [] if scanned else ["未发现可审查的知识文件"],
        "conclusions": "只读审查完成，未执行变更",
    }


def review_validators(root) -> dict[str, Any]:
    """Return read-only checkers for the Validation engine. Never writes."""
    from pathlib import Path

    root = Path(root)

    def structure():
        knowledge = root / "knowledge"
        if not knowledge.is_dir():
            return {"status": "incomplete", "location": "knowledge", "reason": "缺少 knowledge 目录"}
        failed: list[str] = []
        scanned = 0
        for path in sorted(knowledge.rglob("*.md")):
            if path.is_symlink() or not path.is_file():
                continue
            scanned += 1
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(root).as_posix()
            if not text.strip():
                failed.append(f"{rel}: 空文件")
            elif not text.lstrip().startswith("---"):
                failed.append(f"{rel}: 缺少 frontmatter")
        if not scanned:
            return {"status": "incomplete", "location": "knowledge", "reason": "未发现可审查的知识文件"}
        if failed:
            return {
                "status": "fail",
                "location": failed[0].split(":", 1)[0],
                "reason": "; ".join(failed),
            }
        return {"status": "pass", "location": "knowledge", "reason": ""}

    return {"structure": structure}


__all__ = [
    "ACTIONS",
    "Conflict",
    "GateRecord",
    "GovernanceError",
    "LEVELS",
    "RESULTS",
    "can_write",
    "classify_source",
    "evaluate_gate",
    "require_write",
    "review_knowledge",
    "review_validators",
    "validate_gate_record",
]
