"""SDX shared contracts: IDEA-ID, stage artifacts, lifecycle, baseline, tracing.

Pure contracts with no runtime dependency. IDEA-ID is ``{YYMMDD}-{slug}``;
stable identifiers (IDEA-ID, FR/BR/NFR/UC/US/AC/NAC, ADR numbers) are never
reordered or reused. Approval state and baseline validity are separate: a
baseline change re-reviews the affected scope and never rewrites state.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date as calendar_date
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

STAGE_PREFIXES = ("SOLUTION", "ANALYSIS", "REQUIREMENT", "SRS", "PRD", "ASD", "FSD", "DSD", "TDS")
APPROVAL_STATES = ("draft", "review", "approved", "superseded", "withdrawn")
BASELINE_STATES = ("valid", "stale", "unverified")
ID_FORMATS = {
    "FR": re.compile(r"FR-[0-9]{3}"),
    "BR": re.compile(r"BR-[0-9]{3}"),
    "NFR": re.compile(r"NFR-[0-9]{3}"),
    "UC": re.compile(r"UC-[0-9]{3}"),
    "US": re.compile(r"US-[0-9]{3}"),
    "AC": re.compile(r"AC-[0-9]{3}"),
    "NAC": re.compile(r"NAC-[0-9]{3}"),
}
_GOAL = re.compile(r"G[1-9][0-9]*")
_MILESTONE = re.compile(r"M[1-9][0-9]*(?:（[^（）(){}]+）|\([^（）(){}]+\))")
_FSD_NAME = re.compile(r"FSD-(?P<idea>.+)-(?P<n>[0-9]+)-(?P<label>.+)\.md")


class SharedContractError(ValueError):
    """Identity, lifecycle, baseline or traceability input is invalid."""


@dataclass(frozen=True)
class ArtifactReference:
    """Exact direct reference to one revision of an artifact."""

    identity: str
    version: str
    digest: str

    def __post_init__(self) -> None:
        if not self.identity.strip() or not self.version.strip():
            raise SharedContractError("产物引用须包含身份与版本")
        if not re.fullmatch(r"[0-9a-f]{64}", self.digest):
            raise SharedContractError("产物引用须包含 SHA-256 摘要")

    def verify(self, *, identity: str, version: str, content: bytes) -> None:
        if identity != self.identity:
            raise SharedContractError(f"产物身份不匹配: {self.identity} → {identity}")
        if version != self.version:
            raise SharedContractError(f"产物版本不匹配: {self.identity} {self.version} → {version}")
        if sha256(content).hexdigest() != self.digest:
            raise SharedContractError(f"产物摘要不匹配: {self.identity} {self.version}")


def parse_idea_id(value: str) -> tuple[str, str]:
    """Return ``(date, slug)`` for ``{YYMMDD}-{slug}``; anything else fails."""
    match = re.fullmatch(r"(?P<date>[0-9]{6})-(?P<slug>[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)", str(value))
    if not match:
        raise SharedContractError(f"非法 IDEA-ID: {value!r}")
    date = match.group("date")
    try:
        calendar_date(2000 + int(date[:2]), int(date[2:4]), int(date[4:]))
    except ValueError as exc:
        raise SharedContractError(f"IDEA-ID 日期非法: {date}") from exc
    return date, match.group("slug")


def stage_identifier(prefix: str, idea_id: str) -> str:
    if prefix not in STAGE_PREFIXES:
        raise SharedContractError(f"未知阶段前缀: {prefix}")
    parse_idea_id(idea_id)
    return f"{prefix}-{idea_id}"


def parse_fsd_filename(name: str) -> dict[str, Any]:
    """Parse ``FSD-{IDEA-ID}-{N}-<归属标签>.md``.

    The rightmost pure-digit segment is ``N``; everything before it is the
    IDEA-ID (may itself contain digits and hyphens).
    """
    match = _FSD_NAME.fullmatch(name)
    if not match:
        raise SharedContractError(f"FSD 文件名非法或旧前缀已退役: {name}")
    n = match.group("n")
    if int(n) < 1:
        raise SharedContractError(f"FSD 序号 N 须为正整数: {name}")
    parse_idea_id(match.group("idea"))
    return {
        "id": match.group("idea"),
        "n": int(n),
        "label": match.group("label"),
        "name": name,
    }


def ownership_label(app: str, ms: str | None = None) -> str:
    """Derive the FSD ownership label from APP/MS entity slugs.

    ``MS`` is omitted when it equals ``APP``; an ``MS`` that starts with
    ``APP`` keeps only its incremental suffix.
    """
    if not app:
        raise SharedContractError("归属标签缺少 APP")
    if not ms or ms == app:
        return app
    if ms.startswith(app):
        suffix = ms[len(app):].lstrip("-")
        if suffix:
            return f"{app}-{suffix}"
        return app
    return f"{app}-{ms}"


def validate_approval_transition(current: str, nxt: str) -> str:
    """Approval states: draft→review→approved; approved may be superseded/withdrawn."""
    if current not in APPROVAL_STATES or nxt not in APPROVAL_STATES:
        raise SharedContractError(f"未知审批状态: {current!r} → {nxt!r}")
    allowed = {
        "draft": {"review"},
        "review": {"approved", "draft"},
        "approved": {"superseded", "withdrawn"},
        "superseded": set(),
        "withdrawn": set(),
    }
    if nxt not in allowed.get(current, set()):
        raise SharedContractError(f"非法审批转换: {current} → {nxt}")
    return nxt


def baseline_after_change(state: str, *, changed_scope: Sequence[str] = ()) -> str:
    """A baseline change re-reviews affected scope; it never auto rewrites state."""
    if state not in BASELINE_STATES:
        raise SharedContractError(f"未知基线状态: {state!r}")
    if changed_scope and state == "valid":
        return "stale"
    return state


def reverse_impact(refs: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """Derive reverse impact from direct references (used-by lists)."""
    impact: dict[str, list[str]] = {}
    for source, targets in refs.items():
        for target in targets:
            impact.setdefault(str(target), [])
            if str(source) not in impact[str(target)]:
                impact[str(target)].append(str(source))
    return {key: sorted(value) for key, value in sorted(impact.items())}


def coverage_matrix(produced: Iterable[str], required: Iterable[str]) -> dict[str, Any]:
    """Coverage = produced ∩ required; gaps are required minus produced."""
    have = set(produced)
    want = set(required)
    return {
        "produced": sorted(have),
        "required": sorted(want),
        "covered": sorted(have & want),
        "gaps": sorted(want - have),
        "unreferenced": sorted(have - want),
    }


def _baseline_map(baseline: Mapping[str, Any] | None) -> dict[str, str]:
    if not baseline:
        return {}
    raw = baseline.get("artifacts") if isinstance(baseline.get("artifacts"), Mapping) else baseline
    mapped: dict[str, str] = {}
    for key, value in dict(raw).items():
        if key in {"schema_version", "handoff_target", "required"}:
            continue
        if isinstance(value, Mapping):
            digest = value.get("sha256")
            if isinstance(digest, str) and digest:
                mapped[str(key)] = digest
        elif isinstance(value, str) and value:
            mapped[str(key)] = value
    return mapped


def review_delivery(
    *,
    artifacts: Mapping[str, Any],
    handoff_target: str,
    required: Sequence[str],
    baseline: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Read-only trace and readiness report. Missing or unreadable items are gaps."""
    produced: list[str] = []
    evidence: list[str] = []
    unverifiable: list[str] = []
    hashes: dict[str, str] = {}
    for name in required:
        raw = artifacts.get(name)
        path = Path(raw) if raw is not None else None
        if path is None or not path.is_file():
            unverifiable.append(str(name))
            continue
        try:
            content = path.read_bytes()
        except OSError:
            unverifiable.append(str(name))
            continue
        produced.append(str(name))
        evidence.append(str(path))
        hashes[str(name)] = sha256(content).hexdigest()
    matrix = coverage_matrix(produced, required)
    gaps = list(matrix["gaps"])
    expected = _baseline_map(baseline)
    incomplete: list[str] = []
    drift: list[str] = []
    if not expected:
        incomplete.append("baseline")
    else:
        for name in produced:
            digest = expected.get(name)
            if not digest:
                incomplete.append(f"baseline:{name}")
            elif hashes.get(name) != digest:
                drift.append(name)
    impact = list(gaps) + drift
    blocked = bool(gaps or unverifiable or drift or incomplete)
    conclusions = ["incomplete"] if blocked else ["ready"]
    suggestions: list[str] = []
    if gaps:
        suggestions.append("补齐缺失或不可读产物后再交接")
    if drift:
        suggestions.append("基线已漂移，复核受影响产物后再交接")
    if incomplete:
        suggestions.append("补齐缺失检查后再判定交接就绪")
    return {
        "scope": {
            "handoff_target": handoff_target,
            "required": list(required),
            "baseline": dict(baseline or {}),
        },
        "conclusions": conclusions,
        "evidence": evidence,
        "impact": impact,
        "gaps": gaps,
        "unverifiable": unverifiable,
        "suggestions": suggestions,
        "coverage": matrix,
        "hashes": hashes,
        "drift": drift,
        "incomplete": incomplete,
        "writes": False,
    }


__all__ = [
    "APPROVAL_STATES",
    "ArtifactReference",
    "BASELINE_STATES",
    "STAGE_PREFIXES",
    "SharedContractError",
    "baseline_after_change",
    "coverage_matrix",
    "ownership_label",
    "parse_fsd_filename",
    "parse_idea_id",
    "reverse_impact",
    "review_delivery",
    "stage_identifier",
    "validate_approval_transition",
]


COVERAGE_STATES = (
    "已承接",
    "部分承接",
    "未承接",
    "无需承接",
    "待核实",
)
DERIVED_VIEWS = (
    "EC→BU",
    "DC→PD",
    "步骤→系统",
    "DC→SC",
    "SC→AC",
    "对象→存储",
    "功能→入口",
    "技术能力→实现",
)


def coverage_state(
    *,
    required: bool = True,
    linked: bool = False,
    partial: bool = False,
    evidence: str | None = "verified",
) -> str:
    """Classify one view relation without treating missing evidence as a gap."""
    evidence = (evidence or "unverified").lower()
    if not required:
        return "无需承接"
    if evidence in {"unverified", "unknown", "missing"} or evidence == "":
        return "待核实"
    if linked and not partial:
        return "已承接"
    if partial or linked:
        return "部分承接"
    return "未承接"


def derived_views(edges: Mapping[str, Iterable[str]] | Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return the eight cross-layer views from the same federation edge sample.

    Each item contains a stable view key, covered links and gaps.  The function
    is intentionally read-only and keeps missing evidence separate from gaps.
    """
    by_verb: dict[str, set[str]] = {}
    if isinstance(edges, Mapping):
        for verb, values in edges.items():
            by_verb[str(verb)] = {str(value) for value in values}
    else:
        for item in edges:
            if not isinstance(item, Mapping):
                continue
            verb = str(item.get("verb") or item.get("relation") or "")
            source = str(item.get("source") or "")
            target = str(item.get("target") or "")
            if verb and source and target:
                by_verb.setdefault(verb, set()).add(f"{source}→{target}")
    specs = (
        ("EC→BU", ("maps_to", "implements_to"), "EC", "BU"),
        ("DC→PD", ("maps_to", "uses_to"), "DC", "PD"),
        ("步骤→系统", ("uses_to", "implements_to"), "SCN", "SYS"),
        ("DC→SC", ("implements_to", "uses_to"), "DC", "SC"),
        ("SC→AC", ("implements_to", "supports_to"), "SC", "AC"),
        ("对象→存储", ("maps_to", "implements_to", "uses_to"), "BO", ("DS", "ENT", "PDS")),
        ("功能→入口", ("implements_to", "supports_to", "uses_to"), "FT", ("API", "AC")),
        ("技术能力→实现", ("implements_to", "uses_to"), "TC", ("MW", "CMP")),
    )
    result: list[dict[str, Any]] = []
    for key, verbs, source_prefix, target_prefixes in specs:
        if isinstance(target_prefixes, str):
            target_prefixes = (target_prefixes,)
        links = sorted(edge for verb in verbs for edge in by_verb.get(verb, set())
                       if edge.split("→", 1)[0].startswith(source_prefix + "-")
                       and edge.split("→", 1)[-1].startswith(tuple(x + "-" for x in target_prefixes)))
        result.append({"view": key, "links": links, "gaps": [] if links else [key],
                       "state": coverage_state(required=True, linked=bool(links))})
    return result


def reverse_impact_graph(edges: Mapping[str, Iterable[str]]) -> dict[str, list[str]]:
    """Deduplicated reverse lookup with cycle safety."""
    return reverse_impact(edges)


__all__.extend(["COVERAGE_STATES", "DERIVED_VIEWS", "coverage_state", "derived_views", "reverse_impact_graph", "validate_delivery_constraints", "handoff_summary"])


def validate_delivery_constraints(records: Sequence[Mapping[str, Any]]) -> list[str]:
    """Ticket #13: two MVP delivery chains keep source, parent and digest boundaries.

    Records use public IDs only (SRS/PRD/ASD/FSD/DSD/TDS). The function returns
    explicit diagnostics and never rewrites central specifications.
    """
    errors: list[str] = []
    by_id = {str(item.get("id")): item for item in records if isinstance(item, Mapping) and item.get("id")}
    for item in records:
        if not isinstance(item, Mapping): continue
        identity = str(item.get("id") or "")
        parent = str(item.get("parent") or "")
        if parent and parent not in by_id:
            errors.append(f"missing parent: {identity} -> {parent}")
        if identity.startswith(("FEATURE-", "FUNCTION-", "TDD-", "PAGE-")):
            errors.append(f"retired identity: {identity}")
        if identity.startswith("FSD-") and "/fsds/" not in str(item.get("path") or ""):
            errors.append(f"FSD must live under fsds: {identity}")
        if item.get("central_spec_written"):
            errors.append(f"central spec must stay read-only: {identity}")
    return errors


def handoff_summary(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize a delivery chain by layer without mutating artifacts."""
    counts: dict[str, int] = {}
    for item in records:
        if not isinstance(item, Mapping): continue
        ident = str(item.get("id") or "")
        prefix = ident.split("-", 1)[0]
        counts[prefix] = counts.get(prefix, 0) + 1
    return {"counts": counts, "read_only": True, "errors": validate_delivery_constraints(records)}
