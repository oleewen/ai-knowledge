"""Merge maintenance: chunk source, compare and resolve, plan, atomic adopt.

Protects unadopted content and never writes the source. Re-checks baseline
before write; structured entities go through Instance; fact changes go through
Governance.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from modules.knowledge.authoring.authoring import governance

HEADING_RE = re.compile(r"^(#{2,3})\s+(.+?)\s*$")


class MergeError(ValueError):
    """Merge input, resolution or baseline is invalid."""


@dataclass(frozen=True)
class Chunk:
    heading: str
    level: int
    body: str

    @property
    def text(self) -> str:
        return f"{'#' * self.level} {self.heading}\n\n{self.body.strip()}\n"


@dataclass(frozen=True)
class Resolution:
    index: int
    action: str          # adopt | skip | conflict
    reason: str = ""


@dataclass
class MergePlan:
    source: str
    target: str
    chunks: tuple[Chunk, ...]
    resolutions: tuple[Resolution, ...]

    @property
    def adopted(self) -> tuple[Chunk, ...]:
        return tuple(c for c, r in zip(self.chunks, self.resolutions) if r.action == "adopt")

    @property
    def conflicts(self) -> tuple[Resolution, ...]:
        return tuple(r for r in self.resolutions if r.action == "conflict")


def chunk_document(text: str) -> tuple[Chunk, ...]:
    """Split by each H2/H3 heading into deterministic chunks (H3 stays its own chunk)."""
    chunks: list[Chunk] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = HEADING_RE.match(lines[index])
        if not match:
            index += 1
            continue
        level = len(match.group(1))
        heading = match.group(2).strip()
        body: list[str] = []
        index += 1
        while index < len(lines):
            nxt = HEADING_RE.match(lines[index])
            if nxt:
                break
            body.append(lines[index])
            index += 1
        chunks.append(Chunk(heading, level, "\n".join(body).strip()))
    return tuple(chunks)


def plan_merge(source_text: str, target_text: str, resolutions: Sequence[Resolution]) -> MergePlan:
    chunks = chunk_document(source_text)
    if len(resolutions) != len(chunks):
        raise MergeError("逐项决议必须与分块一一对应")
    for res in resolutions:
        if res.action not in ("adopt", "skip", "conflict"):
            raise MergeError(f"非法决议动作: {res.action}")
    return MergePlan(source="", target="", chunks=chunks, resolutions=tuple(resolutions))


def apply_merge(target_text: str, plan: MergePlan) -> str:
    """Apply only adopted chunks into matching H2 sections; unadopted content untouched."""
    if plan.conflicts:
        raise MergeError("存在未裁决冲突，拒绝写入")
    result = target_text
    for chunk in plan.adopted:
        marker = f"{'#' * chunk.level} {chunk.heading}"
        body = chunk.body.strip()
        if marker in result:
            start = result.index(marker)
            line_end = result.find("\n", start)
            if line_end < 0:
                line_end = len(result)
            nxt_heading = re.search(r"^#{1,3} ", result[line_end + 1:], re.MULTILINE)
            end = line_end + 1 + nxt_heading.start() if nxt_heading else len(result)
            result = result[:line_end + 1] + "\n" + body + "\n\n" + result[end:]
        else:
            result = result.rstrip("\n") + f"\n\n{chunk.text}"
    return result


def build_adoption_source(plan: MergePlan) -> str:
    lines = ["# 合并采纳清单", ""]
    for chunk, res in zip(plan.chunks, plan.resolutions):
        lines.append(f"- [{res.action}] {chunk.heading}")
    return "\n".join(lines) + "\n"


def baseline_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def require_write(*, authorized: bool, baseline_ok: bool, conflict_closed: bool = True) -> None:
    if not authorized:
        raise MergeError("合并写入需要授权")
    if not baseline_ok:
        raise MergeError("基线已变化，拒绝写入")
    if not conflict_closed:
        raise MergeError("存在未闭合冲突，拒绝写入")


def _as_path(value) -> Path:
    return value if isinstance(value, Path) else Path(value)


def managed_target(path) -> bool:
    parts = _as_path(path).parts
    return "knowledge" in parts


def preview_document_merge(source, target, resolutions: Sequence[Resolution]) -> dict[str, Any]:
    """Build a merge plan from a read-only source and an existing target. Never writes."""
    source_path = _as_path(source)
    target_path = _as_path(target)
    if not source_path.is_file():
        raise MergeError("源文件不存在或不可读")
    if not target_path.is_file():
        raise MergeError("目标不存在，不新建目标；交通用创作或专属技能")
    if source_path.resolve() == target_path.resolve():
        raise MergeError("源与目标相同，拒绝写入以守住源只读")
    source_text = source_path.read_text(encoding="utf-8")
    target_text = target_path.read_text(encoding="utf-8")
    plan = plan_merge(source_text, target_text, resolutions)
    return {
        "writes": False,
        "source": str(source_path),
        "target": str(target_path),
        "baseline": {
            "source": baseline_digest(source_text),
            "target": baseline_digest(target_text),
        },
        "adoption": build_adoption_source(plan),
        "adopted": [chunk.heading for chunk in plan.adopted],
        "skipped": [chunk.heading for chunk, res in zip(plan.chunks, plan.resolutions) if res.action == "skip"],
        "conflicts": [res.index for res in plan.conflicts],
        "managed": managed_target(target_path),
        "handoff": None,
    }


def _gate_mapping(gate) -> Mapping[str, Any]:
    if isinstance(gate, governance.GateRecord):
        payload = gate.to_dict()
        if gate.diff_proof:
            payload["diff_proof"] = gate.diff_proof
        return payload
    if isinstance(gate, Mapping):
        return gate
    raise MergeError("治理门禁记录无效")


def _require_managed_gate(gate, source_text: str, target_text: str) -> None:
    if gate is None:
        raise MergeError("受管目标须通过治理门禁")
    try:
        record = governance.validate_gate_record(_gate_mapping(gate))
        governance.require_write(record)
    except governance.GovernanceError as exc:
        raise MergeError(str(exc)) from exc
    if record.result == "PASS":
        if not any(record.scan_scope.get(level) for level in governance.LEVELS):
            raise MergeError("PASS 门禁缺少扫描范围")
        if not record.source_snapshots or not record.target_snapshots:
            raise MergeError("PASS 门禁缺少来源或目标快照")
        if not str(record.write_authorization).strip():
            raise MergeError("PASS 门禁缺少写入授权")
    source_hash = baseline_digest(source_text)
    target_hash = baseline_digest(target_text)
    source_hashes = {digest for _, digest in record.source_snapshots}
    target_hashes = {digest for _, digest in record.target_snapshots}
    if source_hash not in source_hashes or target_hash not in target_hashes:
        raise MergeError("治理快照与当前来源或目标不符")


def apply_document_merge(
    source,
    target,
    resolutions: Sequence[Resolution],
    *,
    authorized: bool,
    baseline: Mapping[str, str],
    gate=None,
) -> dict[str, Any]:
    preview = preview_document_merge(source, target, resolutions)
    baseline_ok = dict(preview["baseline"]) == dict(baseline)
    require_write(
        authorized=authorized,
        baseline_ok=baseline_ok,
        conflict_closed=not preview["conflicts"],
    )
    source_path = _as_path(source)
    target_path = _as_path(target)
    source_text = source_path.read_text(encoding="utf-8")
    target_text = target_path.read_text(encoding="utf-8")
    if preview["managed"]:
        _require_managed_gate(gate, source_text, target_text)
    plan = plan_merge(source_text, target_text, resolutions)
    written = apply_merge(target_text, plan)
    target_path.write_text(written, encoding="utf-8")
    if source_path.read_text(encoding="utf-8") != source_text:
        raise MergeError("源文件被改写，拒绝继续")
    return {
        "writes": True,
        "source": str(source_path),
        "target": str(target_path),
        "adoption": preview["adoption"],
        "baseline": preview["baseline"],
    }


__all__ = [
    "Chunk",
    "MergeError",
    "MergePlan",
    "Resolution",
    "apply_document_merge",
    "apply_merge",
    "baseline_digest",
    "build_adoption_source",
    "chunk_document",
    "managed_target",
    "plan_merge",
    "preview_document_merge",
    "require_write",
]
