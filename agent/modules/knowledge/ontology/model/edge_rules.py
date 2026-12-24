"""关系允许边判定的共用契约。

引擎实体图（ontology engine 的 graph）与统一校验（knowledge_validation）曾各自实现一份
「元层级与领域类 id 都参与匹配」的判定，以及从关系声明派生允许边与反向动词的规则。两份
实现漂移过一次：统一校验的 `kind()` 一度早返回领域类 id，使领域实体失去通用关系语义。

本模块是该语义的唯一实现：调用方只装配数据（允许边表、实体候选 kind、关系声明），
规范化、匹配与派生都在此集中，两侧不再各写一份。

只依赖标准库：统一校验的 bootstrap 与迁移路径只取 `kind()`，不得因本模块引入 rdflib 或 yaml。
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

_LEVEL_KIND = re.compile(r"^([A-Z][A-Z0-9]*)-L(\d+)$")


def normalize_kind(value: Any) -> str:
    """规范化层级或类型标识：`BSD-L3` → `BSD3`、`TC-L4` → `TC4`，其余原样返回。"""
    text = str(value if value is not None else "").strip()
    match = _LEVEL_KIND.fullmatch(text)
    return f"{match.group(1)}{match.group(2)}" if match else text


def entity_kinds(*values: Any) -> tuple[str, ...]:
    """实体可匹配的候选 kind：元层级与领域类 id 都参与；去空、去重、保序。"""
    kinds: list[str] = []
    for value in values:
        kind = normalize_kind(value)
        if kind and kind not in kinds:
            kinds.append(kind)
    return tuple(kinds)


def edge_allowed(edges: Any, source_kinds: Iterable[str], target_kinds: Iterable[str]) -> bool:
    """任一「源候选 × 目标候选」命中允许边即允许；`edges` 为空或缺省视为无允许边。"""
    allowed = edges if isinstance(edges, (set, frozenset)) else set(edges or ())
    for source in source_kinds:
        for target in target_kinds:
            if (source, target) in allowed:
                return True
    return False


def relation_specs(properties: Any) -> list[Mapping[str, Any]]:
    """取出关系声明：v1 的 `verbs` 列表与 v2 的 `relations` 映射（可带 `properties` 包装）。"""
    specs: list[Mapping[str, Any]] = []
    if not isinstance(properties, Mapping):
        return specs
    verbs = properties.get("verbs")
    if isinstance(verbs, list):
        specs.extend(item for item in verbs if isinstance(item, Mapping) and item.get("verb"))
    relations = properties.get("relations")
    if isinstance(relations, Mapping):
        for spec in relations.values():
            if not isinstance(spec, Mapping):
                continue
            inner = spec.get("properties")
            spec = inner if isinstance(inner, Mapping) else spec
            if spec.get("verb"):
                specs.append(spec)
    return specs


def relation_inverse(specs: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """双向反向动词表：声明了 reverse 的关系同时登记 verb→reverse 与 reverse→verb。

    先声明者生效；重复声明按契约不该出现。未声明 reverse 的关系不登记，两侧都不因此
    要求对端回写同名动词。
    """
    inverse: dict[str, str] = {}
    for spec in specs:
        verb = spec.get("verb")
        reverse = spec.get("reverse")
        if not (isinstance(verb, str) and verb and isinstance(reverse, str) and reverse):
            continue
        inverse.setdefault(verb, reverse)
        inverse.setdefault(reverse, verb)
    return inverse


def apply_reverse_edges(
    allowed: dict[str, set],
    forward: Mapping[str, Iterable[tuple[str, str]]],
    specs: Iterable[Mapping[str, Any]],
) -> None:
    """按声明的正向动词生成反向允许边；正向动词在允许边表中没有条目时不生成。

    只遍历声明过的正向动词，反向动词不会用自己的边反向覆盖正向边。
    """
    for spec in specs:
        verb = spec.get("verb")
        reverse = spec.get("reverse")
        if not (isinstance(verb, str) and verb and isinstance(reverse, str) and reverse):
            continue
        if verb not in forward:
            continue
        allowed[str(reverse)] = {(target, source) for source, target in forward[verb]}


def apply_domain_relations(
    allowed: dict[str, set],
    inverse: dict[str, str],
    specs: Iterable[Mapping[str, Any]],
) -> None:
    """把声明式关系的端点并入允许边表（并集，不覆盖既有边），并登记双向反向动词。

    领域关系不得与元本体已声明的 verb/reverse 重名，因此并集与「元本体优先」在合规
    schema 上等价；并集不会让已有边消失。
    """
    for spec in specs:
        verb = spec.get("verb")
        domain = spec.get("domain")
        rng = spec.get("range")
        if not (isinstance(verb, str) and verb and isinstance(domain, str) and domain
                and isinstance(rng, str) and rng):
            continue
        reverse = spec.get("reverse")
        reverse = reverse if isinstance(reverse, str) and reverse else ""
        source_kind = normalize_kind(domain)
        target_kind = normalize_kind(rng)
        allowed.setdefault(verb, set()).add((source_kind, target_kind))
        if reverse:
            allowed.setdefault(reverse, set()).add((target_kind, source_kind))
            inverse.setdefault(verb, reverse)
            inverse.setdefault(reverse, verb)


_RUNTIME_FIELDS = (
    "runtime_version", "configuration_source", "deployment",
    "quality_requirements", "monitoring", "alerting", "diagnosis",
    "rollback", "recovery", "migration",
)
_SECRET_MARKERS = ("password=", "token=", "secret=")


def technology_findings(meta: Mapping[str, Any], body: str, schema: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """Return schema-driven technical runtime/credential findings."""
    if str(meta.get("perspective") or "") != "technical":
        return []
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    runtime = constraints.get("runtime_evidence") if isinstance(constraints.get("runtime_evidence"), Mapping) else {}
    credential = constraints.get("credential_safety") if isinstance(constraints.get("credential_safety"), Mapping) else {}
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type")))
    findings: list[tuple[str, str, str]] = []
    status = str(meta.get("evidence_status") or "").strip().upper()
    required = [str(name) for name in runtime.get("required_for_verified", []) or []]
    runtime_applies = bool(kinds & set(runtime.get("applies_to", []) or []))
    adopted = bool(status) or any(str(meta.get(name) or "").strip() for name in (*_RUNTIME_FIELDS, "credential_ref"))
    if runtime_applies and adopted:
        missing = [name for name in required if not (isinstance(meta.get(name), str) and meta.get(name).strip())]
        verified = runtime.get("verified_status") or "VERIFIED"
        if missing:
            findings.append(("UNVERIFIED", "technology.runtime_evidence", "缺少运行机制依据: " + ", ".join(missing)))
        elif status != verified:
            findings.append(("UNVERIFIED", "technology.runtime_evidence", f"证据状态为 {status or '未声明'}，不能判为 VERIFIED"))
        else:
            findings.append(("PASS", "technology.runtime_evidence", "版本、配置来源、部署位置、质量要求、监控、告警、诊断、回滚、恢复均已登记"))
    credential_applies = bool(kinds & set(credential.get("applies_to", []) or []))
    if credential_applies:
        field = str(credential.get("field") or "credential_ref")
        value = meta.get(field)
        lowered = str(body or "").lower()
        inline = any(marker in lowered for marker in _SECRET_MARKERS)
        if isinstance(value, str) and value.strip():
            prefix = str(credential.get("required_reference_prefix") or "ref:")
            unsafe = (not value.startswith(prefix)) or "=" in value or " " in value
            if unsafe or inline:
                findings.append(("FAIL", "technology.credential_safety", "凭据仅允许安全引用，禁止内联秘密值"))
            else:
                findings.append(("PASS", "technology.credential_safety", "凭据使用安全引用"))
        elif inline:
            findings.append(("FAIL", "technology.credential_safety", "正文包含内联凭据值，凭据仅允许安全引用"))
    return findings
