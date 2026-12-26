"""Layered distillation: application -> system -> business -> enterprise, offline.

Reads Federation-declared attribution scope only; full comparison replaces
only clearly attributed candidates in scope and preserves other sources.
Incomplete coverage is reported as a gap and only unrelated verified changes
may be written.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

LAYERS = ("application", "system", "business", "enterprise")
EDGE = {"system": "application", "business": "system", "enterprise": "business"}


class DistillError(ValueError):
    """Layer edge, attribution scope or coverage input is invalid."""


@dataclass(frozen=True)
class DistillCandidate:
    key: str
    text: str
    source_layer: str
    owner: str = ""
    digest: str = ""

    def __post_init__(self):
        if not self.digest:
            object.__setattr__(self, "digest", hashlib.sha256(self.text.encode("utf-8")).hexdigest())


@dataclass(frozen=True)
class DistillPlan:
    target_layer: str
    source_layer: str
    scope: tuple[str, ...]
    replace_keys: tuple[str, ...]
    preserved_keys: tuple[str, ...]
    gaps: tuple[str, ...] = ()

    @property
    def writable(self) -> bool:
        return not self.gaps


def validate_edge(target_layer: str, source_layer: str) -> None:
    if target_layer not in EDGE:
        raise DistillError(f"仅支持 system/business/enterprise 蒸馏目标层: {target_layer!r}")
    if EDGE[target_layer] != source_layer:
        raise DistillError(f"层边只允许 {EDGE[target_layer]} -> {target_layer}")


def compare(
    target_layer: str,
    source_layer: str,
    candidates: Sequence[DistillCandidate],
    existing: Mapping[str, DistillCandidate],
    *,
    scope: set[str],
    readable: bool = True,
) -> DistillPlan:
    """Full comparison: replace only in-scope attributed candidates."""
    validate_edge(target_layer, source_layer)
    gaps: list[str] = []
    if not readable:
        gaps.append("归属范围不可读或覆盖不完整")
    replace_keys: list[str] = []
    preserved: list[str] = []
    for candidate in candidates:
        if candidate.source_layer != source_layer:
            raise DistillError(f"候选层 {candidate.source_layer} 与源层 {source_layer} 不符")
        if candidate.owner in scope:
            replace_keys.append(candidate.key)
        else:
            preserved.append(candidate.key)
    for key in existing:
        if key not in replace_keys:
            preserved.append(key)
    return DistillPlan(
        target_layer=target_layer,
        source_layer=source_layer,
        scope=tuple(sorted(scope)),
        replace_keys=tuple(sorted(set(replace_keys))),
        preserved_keys=tuple(sorted(set(preserved))),
        gaps=tuple(gaps),
    )


def distill_gaps(plan: DistillPlan) -> tuple[str, ...]:
    return plan.gaps


def attribution_scope(doc, *, receipt=None) -> dict:
    """Read Federation ownership. Consumption registrations do not participate."""
    from pathlib import Path

    from modules.knowledge.federation.manifest import read as read_manifest

    root = Path(doc)
    path = root / "knowledge-links.yaml"
    try:
        entries = read_manifest(path)
    except (OSError, ValueError) as exc:
        return {"owners": [], "readable": False, "gaps": [str(exc)]}
    owners = [str(item.get("name")) for item in entries if item.get("type") == "child" and item.get("name")]
    scope = {"owners": owners, "readable": True, "gaps": []}
    if receipt is not None:
        from modules.knowledge.federation.links import resolve_link_path

        if [e.get("dir") for e in entries if e["type"] == "meta"] != ["system"]:
            raise DistillError("回执接收方须为系统库")
        matches = []
        for entry in entries:
            if entry["type"] != "child":
                continue
            base = resolve_link_path(root, entry["path"])
            child = (base / entry.get("dir", "")).resolve()
            child.relative_to(base)
            if receipt.resolve().is_relative_to(child):
                matches.append(entry["name"])
        if len(matches) != 1 or owners.count(matches[0]) != 1:
            raise DistillError("回执须唯一归属已登记应用")
        scope["receipt_owner"] = matches[0]
    return scope


def _instant(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise DistillError("规则与申请时间须含时区")
    return stamp


def _review_threshold(row, rule):
    if row["clause"] != rule["clause"] or not rule["source"]:
        raise DistillError("规则依据与回执条款不匹配")
    row["rule"] = rule
    if row["identity"] not in rule["identities"] or row["entry"] not in rule["entries"]:
        return "不适用"
    if row.get("matched", True) is not True:
        row["gaps"].append("未匹配分发条件")
        return "待核实"
    threshold = rule["new" if _instant(row["at"]) >= _instant(rule["effective"]) else "old"]
    if type(row.get("amount")) is not int or row["amount"] < 0:
        raise DistillError("金额与门槛须为非负整数元")
    row["threshold"] = threshold
    if type(row.get("reviewed")) is not bool:
        row["gaps"].append("缺复核行为")
        return "待核实"
    return "符合" if row["reviewed"] == (row["amount"] >= threshold) else "偏差"


def review_receipts(rows, scope, rule=None):
    """Keep each contribution tied to its owner, clause and observed scope."""
    if not scope.get("receipt_owner") or not isinstance(rows, list) or not rows:
        raise DistillError("须由系统库接收非空应用回执列表")
    if rule is not None:
        for field in ("identities", "entries"):
            values = rule.get(field)
            if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
                raise DistillError(f"缺少规则范围 {field}")
        if any(type(rule.get(k)) is not int or rule[k] < 0 for k in ("old", "new")):
            raise DistillError("门槛须为非负整数元")
        _instant(rule["effective"])
    candidates = {}
    reports, gaps = [], []
    fields = ("owner", "kind", "operation", "clause", "identity", "entry", "environment", "version")
    for row in rows:
        if row["owner"] != scope["receipt_owner"] or row["kind"] not in {"能力", "条款", "协作", "数据", "偏差"}:
            raise DistillError("回执归属或类别无效")
        for field in (*fields, "behavior", "impact"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise DistillError(f"缺少回执字段 {field}")
        if not isinstance(row.get("gaps"), list):
            raise DistillError("须列出缺口")
        if {"threshold", "result", "rule"}.intersection(row):
            raise DistillError("核对结论由系统生成")
        row = dict(row, gaps=list(row["gaps"]))
        row["result"] = _review_threshold(row, rule) if rule else "候选"
        evidence = row.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            row["gaps"].append("缺应用证据")
        if row["kind"] == "协作":
            consumer = row.get("consumer_evidence")
            if not isinstance(consumer, str) or not consumer.strip() or consumer.strip() == str(evidence).strip():
                row["gaps"].append("缺独立消费者证据")
        reports.append(row)
        if row["gaps"]:
            row["result"] = "待核实"
            gaps.append({"entry": row["entry"], "reasons": row["gaps"]})
        if row["result"] in ("不适用", "待核实"):
            continue
        identity = [row[f] for f in fields] + [row.get("at"), row.get("amount")]
        key = "receipt:" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        text = json.dumps(row, ensure_ascii=False, sort_keys=True)
        if "|" in text or key in candidates:
            raise DistillError("回执含表格分隔符或范围冲突")
        candidates[key] = DistillCandidate(key, text, "application", owner=row["owner"])
    if rule:
        covered = {r["entry"] for r in reports if r["result"] in ("符合", "偏差")}
        for entry in sorted(set(rule["entries"]) - covered):
            gaps.append({"entry": entry, "reasons": ["缺适用入口证据"]})
    return list(candidates.values()), reports, gaps


__all__ = [
    "review_receipts",
    "DistillCandidate",
    "DistillError",
    "DistillPlan",
    "EDGE",
    "LAYERS",
    "attribution_scope",
    "compare",
    "distill_gaps",
    "validate_edge",
]
