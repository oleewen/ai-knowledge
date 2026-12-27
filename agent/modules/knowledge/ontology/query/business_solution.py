"""Public, read-only business-solution reasoning helpers.

The helpers implement the D01–D12 contracts over normalized records from the
public knowledge read model.  They never write the knowledge tree.  Every
result keeps missing evidence, missing scope and relative dates explicit, so
callers can distinguish a confirmed gap from an unknown boundary.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping, Sequence

from modules.knowledge.ontology.model.profile import SCHEMA_PATH, validate_entity_id


def _catalog():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    layers = {layer: [] for layer in schema["classes"]["layers"]}
    for item in schema["classes"]["types"]:
        layer = item.get("layer") or item["levels"][0]["layer"]
        layers[layer].append(item["hierarchy"])
    return (
        {layer: tuple(codes) for layer, codes in layers.items()},
        schema["identity"]["scoped_hosts"],
        frozenset(schema["constraints"]["migration_contract"]["forbidden_target_aliases"]),
    )


ENTITY_TYPES, SCOPED_HOSTS, RETIRED_TYPES = _catalog()
TYPE_COUNTS = {layer: len(types) for layer, types in ENTITY_TYPES.items()}
TARGET_STATES = ("已承接", "部分承接", "未承接", "无需承接", "待核实")
CONFORMITY_STATES = ("符合", "例外符合", "不符合", "待核实")
IMPACT_STATES = ("修改", "仅验证", "无影响", "待核实")
PERSPECTIVE_STATES = ("已覆盖", "部分覆盖", "待建设", "待核实", "有据不适用")

# These are inline structures or value concepts, not independent entity types.
INLINE_IDENTIFIERS = ("VSS", "ST", "EP", "EXT", "BI_VALUE")


def catalog_summary() -> dict[str, Any]:
    """Return the D02 contract in a machine-readable shape."""
    return {
        "counts": dict(TYPE_COUNTS),
        "total": sum(TYPE_COUNTS.values()),
        "types": {layer: list(types) for layer, types in ENTITY_TYPES.items()},
        "inline": list(INLINE_IDENTIFIERS),
        "scoped_hosts": dict(SCOPED_HOSTS),
        "retired": sorted(RETIRED_TYPES),
    }


def _kind(row: Mapping[str, Any]) -> str:
    return str(row.get("hierarchy") or row.get("kind") or str(row.get("id", "")).rsplit("/", 1)[-1].split("-", 1)[0])


def _value(row: Mapping[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    return default


def _items(value: Any) -> list[Any]:
    if value in (None, ""):
        return []
    if isinstance(value, Mapping):
        return list(value.values())
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def _edges(row: Mapping[str, Any], verb: str) -> list[str]:
    out = []
    for item in row.get("edges") or row.get("relations") or []:
        if isinstance(item, Mapping) and item.get("verb") == verb and item.get("target"):
            out.append(str(item["target"]))
        elif isinstance(item, (list, tuple)) and len(item) >= 2 and item[0] == verb:
            out.append(str(item[1]))
    return list(dict.fromkeys(out))


def validate_solution_catalog(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate the D02 inventory, placement, duplicates and ambiguous legacy aliases.

    ``records`` may contain target records and migration input.  A legacy record
    is accepted only as migration input with a declared source version or
    semantic meaning; it never becomes an independently writable main definition.
    """
    rows = list(records)
    by_id: dict[str, list[dict[str, Any]]] = {}
    findings: list[dict[str, Any]] = []
    observed: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping) or not row.get("id"):
            continue
        item = dict(row)
        rid = str(item["id"])
        by_id.setdefault(rid, []).append(item)
        kind = _kind(item)
        observed.add(kind)
        owners = [
            layer for layer, kinds in ENTITY_TYPES.items()
            if kind in kinds or (kind == "BSD-L1" and layer == "enterprise") or (kind == "BSD-L2" and layer == "business")
        ]
        if not owners:
            findings.append({"id": rid, "kind": kind, "status": "FAIL", "reason": "未知实体类型或退役别名"})
            continue
        if not item.get("legacy"):
            try:
                validate_entity_id(rid, kind)
            except ValueError as exc:
                findings.append({"id": rid, "kind": kind, "status": "FAIL", "reason": str(exc)})
        layer = str(item.get("layer") or item.get("layer_scope") or "")
        if layer and layer not in owners:
            findings.append({"id": rid, "kind": kind, "status": "FAIL", "reason": f"首次定义层错误: {layer}，应为 {'/'.join(owners)}"})
        if item.get("legacy") and not (item.get("source_version") or item.get("meaning")):
            findings.append({"id": rid, "kind": kind, "status": "UNVERIFIED", "reason": "旧版输入缺少来源版本与语义，不能自动升级"})
        if item.get("dual_write"):
            findings.append({"id": rid, "kind": kind, "status": "FAIL", "reason": "正式写入禁止双写旧新身份"})
    duplicates = {rid: [row.get("path") or row.get("source") or "" for row in group] for rid, group in by_id.items() if len(group) > 1}
    for rid, paths in sorted(duplicates.items()):
        findings.append({"id": rid, "status": "FAIL", "reason": "重复主定义", "paths": paths})
    status = "FAIL" if any(item["status"] == "FAIL" for item in findings) else "INCOMPLETE" if findings else "PASS"
    summary = {
        "counts": dict(TYPE_COUNTS),
        "total": sum(TYPE_COUNTS.values()),
        "observed_types": sorted(observed),
    }
    return {"status": status, "summary": summary, "findings": findings, "writes": False}


def resolve_ec_responsibilities(
    allocations: Sequence[Mapping[str, Any]],
    ec: str,
    *,
    vss: str | None = None,
    service_scope: str | None = None,
) -> dict[str, Any]:
    """D03: return only applicable EC responsibility holders.

    Usage allocations are never promoted to primary responsibility.  When a
    VSS/service scope is provided, an allocation without that scope cannot be
    silently treated as applicable; it remains an unknown candidate.
    """
    primary: list[dict[str, Any]] = []
    collaborators: list[dict[str, Any]] = []
    excluded_users: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    for raw in allocations:
        if not isinstance(raw, Mapping) or str(raw.get("ec") or raw.get("entity") or "") != ec:
            continue
        item = dict(raw)
        role = str(item.get("role") or item.get("allocation_role") or "主责")
        role_l = role.casefold()
        if role_l in {"使用", "使用方", "user", "consumer", "consumer_only", "use"} or item.get("users") and not item.get("responsibility"):
            excluded_users.append(item)
            continue
        item_vss = item.get("vss") or item.get("stage") or item.get("value_stage")
        item_scope = item.get("scope") or item.get("service_scope") or item.get("service_users_scope")
        if vss and item_vss and str(item_vss) != str(vss):
            continue
        if service_scope and item_scope and str(item_scope) != str(service_scope):
            continue
        if (vss and not item_vss) or (service_scope and not item_scope):
            unknown.append(item)
            continue
        if role_l in {"主责", "主责方", "primary", "owner", "lead"}:
            primary.append(item)
        elif role_l in {"协同", "协同方", "collaborator", "support", "supporting"}:
            collaborators.append(item)
        else:
            unknown.append(item)
    # Deduplicate by solution + organization + role + scope while preserving deterministic order.
    def key(item: Mapping[str, Any]) -> tuple[str, str, str, str]:
        return (str(item.get("bs") or ""),
                str(item.get("organization") or item.get("org") or item.get("responsibility_org") or ""),
                str(item.get("role") or ""), str(item.get("scope") or item.get("service_scope") or ""))

    primary = sorted({key(i): i for i in primary}.values(), key=key)
    collaborators = sorted({key(i): i for i in collaborators}.values(), key=key)
    excluded_users = sorted({key(i): i for i in excluded_users}.values(), key=key)
    gaps: list[str] = []
    if not primary and not unknown:
        gaps.append(f"{ec} 缺少主责方")
    if unknown and not primary:
        gaps.append(f"{ec} 主责范围待核实")
    return {
        "ec": ec,
        "vss": vss,
        "service_scope": service_scope,
        "status": "PASS" if primary and not unknown else "UNVERIFIED" if unknown or not primary else "PASS",
        "primary": primary,
        "collaborators": collaborators,
        "excluded_users": excluded_users,
        "unknown_scope_candidates": unknown,
        "gaps": gaps,
        "usage_not_responsibility": True,
    }


def value_stream_view(
    value_chain: Mapping[str, Any],
    value_streams: Sequence[Mapping[str, Any]],
    stages: Sequence[Mapping[str, Any]] | None = None,
    allocations: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return D03 view for VC → VS → VSS with explicit owner gaps."""
    gaps: list[str] = []
    vc_id = str(value_chain.get("id") or "")
    vc_owner = _value(value_chain, "responsibility_org", "end_to_end_owner", "responsible_org")
    if not vc_owner:
        gaps.append(f"{vc_id} 缺少整体结果责任组织")
    streams = []
    for stream in value_streams:
        sid = str(stream.get("id") or "")
        owner = _value(stream, "responsibility_org", "end_to_end_owner", "responsible_org")
        if not owner:
            gaps.append(f"{sid} 缺少唯一端到端责任组织")
        elif isinstance(owner, (list, tuple, set)):
            if len(set(owner)) != 1:
                gaps.append(f"{sid} 的责任组织必须唯一")
            else:
                owner = next(iter(owner))
        selected_stages = []
        for stage in stages or []:
            if str(stage.get("value_stream") or stage.get("parent") or "") not in (sid, "", "None"):
                continue
            stage_id = str(stage.get("id") or stage.get("local_id") or "")
            if not stage_id:
                gaps.append("VSS 缺少稳定局部标识")
            if "required_ec" not in stage:
                gaps.append(f"{sid}/{stage_id} 所需能力待核实")
            selected_stages.append({
                "id": stage_id,
                "participants": stage.get("participants"),
                "inputs": stage.get("inputs"),
                "outputs": stage.get("outputs"),
                "incremental_value": stage.get("incremental_value") or stage.get("value"),
                "entry_condition": stage.get("entry_condition") or stage.get("entered"),
                "exit_condition": stage.get("exit_condition") or stage.get("exited"),
                "handoff": stage.get("handoff") or stage.get("handoff_conditions"),
                "required_ec": stage.get("required_ec"),
                # No fallback to participating BU: absent stays absent.
                "responsibility_org": stage.get("responsibility_org") or stage.get("stage_owner"),
            })
        ec_responsibilities = {}
        if allocations is not None:
            for stage in selected_stages:
                for ec in _items(stage.get("required_ec")):
                    ec_responsibilities[str(ec)] = resolve_ec_responsibilities(allocations, str(ec), vss=stage["id"])
        streams.append({
            "id": sid,
            "value_chain": str(stream.get("value_chain") or vc_id),
            "trigger": _value(stream, "trigger", "trigger_customer"),
            "receiver": _value(stream, "receiver", "customer"),
            "outcome": _value(stream, "outcome", "final_value"),
            "responsibility_org": owner,
            "stages": selected_stages,
            "ec_responsibilities": ec_responsibilities,
        })
    return {"status": "PASS" if not gaps else "INCOMPLETE", "value_chain": str(vc_id), "responsibility_org": vc_owner, "streams": streams, "gaps": gaps}


def solution_bootstrap_checks(
    bs: Mapping[str, Any],
    *,
    enterprise: Mapping[str, Any] | None = None,
    allocations: Sequence[Mapping[str, Any]] = (),
    assignments: Sequence[Mapping[str, Any]] = (),
    libraries: Sequence[Mapping[str, Any]] = (),
    participating_bus: Sequence[str] = (),
    organization_reorg: bool = False,
) -> dict[str, Any]:
    """D01/D03/D08 bootstrap preconditions, without waiting for unrelated BUs."""
    bs_id = str(bs.get("id") or "")
    missing: list[str] = []
    gaps: list[str] = []
    if enterprise is None:
        missing.append("缺少企业库")
    if not _value(bs, "responsibility_org", "responsible_org", "owner_org"):
        missing.append("缺少 BS 主责组织")
    if not _value(bs, "scope", "target_scope", "boundary"):
        missing.append("缺少目标范围")
    own_allocations = [dict(i) for i in allocations if str(i.get("bs") or i.get("segment") or "") in ("", bs_id)]
    if not own_allocations:
        missing.append("缺少能力分配")
    if not _value(bs, "handoff", "handoff_boundary"):
        missing.append("缺少交接")
    if not _value(bs, "effective_standard", "standard"):
        missing.append("缺少有效企业标准")
    owner = _value(bs, "responsibility_org", "responsible_org", "owner_org")
    if isinstance(owner, (list, tuple, set)) and len(set(owner)) != 1:
        missing.append("BS 主责组织必须唯一")
    linked = [dict(lib) for lib in libraries if str(lib.get("bs") or lib.get("segment") or "") == bs_id]
    if len(linked) > 1:
        missing.append("一个 BS 最多对应一个逻辑库")
    participating = []
    for item in own_allocations + list(assignments):
        participating.append({
            "ec": item.get("ec") or item.get("entity"),
            "role": item.get("role") or "主责",
            "scope": item.get("scope"),
            "service_users": item.get("service_users"),
            "vss": item.get("vss"),
        })
    bus = list(dict.fromkeys(str(x) for x in (participating_bus or _items(bs.get("applies_to_bu")) or _items(bs.get("participating_bus")))))
    shared_without_bu = not bus and bool(_value(bs, "responsibility_org", "responsible_org", "owner_org"))
    return {
        "id": bs_id,
        "status": "PASS" if not missing else "FAIL",
        "missing": missing,
        "gaps": gaps,
        "must_not_wait_for": ["其他业务解决方案", "无关事业部"],
        "allocations": participating,
        "participating_bus": bus,
        "shared_without_bu_allowed": shared_without_bu,
        "cross_domain_allowed": True,
        "libraries": linked,
        "max_one_library": len(linked) <= 1,
        "organization_reorg_does_not_rebuild": True,
        "organization_reorg_observed": bool(organization_reorg),
    }


def identity_inheritance(parent: Mapping[str, Any], child: Mapping[str, Any]) -> dict[str, Any]:
    """D05.2/3: derive inherited contract and reject delete/downgrade/redefine."""
    def dims(row: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for item in _items(row.get("dimensions") or row.get("identity_dimensions")):
            if isinstance(item, Mapping) and (item.get("id") or item.get("name")):
                result[str(item.get("id") or item.get("name"))] = dict(item)
        return result
    parent_dims, local = dims(parent), dims(child)
    findings: list[dict[str, Any]] = []
    inherited = {name: dict(spec) for name, spec in parent_dims.items()}
    for name, spec in list(local.items()):
        prior = inherited.get(name)
        if prior is None:
            inherited[name] = dict(spec)
            continue
        if spec.get("deleted") is True or spec.get("removed") is True or spec.get("operation") in ("delete", "remove"):
            findings.append({"dimension": name, "status": "FAIL", "reason": "禁止删除父契约维度"})
            continue
        old_required = bool(prior.get("required", True))
        if "required" in spec and spec["required"] is False and old_required:
            findings.append({"dimension": name, "status": "FAIL", "reason": "禁止降级父契约必选维度"})
        old_sem = spec.get("semantics") or spec.get("meaning")
        prior_sem = prior.get("semantics") or prior.get("meaning")
        if old_sem is not None and prior_sem is not None and old_sem != prior_sem:
            findings.append({"dimension": name, "status": "FAIL", "reason": "禁止改写继承维度语义"})
        # Do not mutate parent; the merged child keeps the narrowed semantics.
        merged = dict(prior)
        merged.update(spec)
        for key in ("value_sources", "required", "semantics", "meaning"):
            if key in prior and key not in spec:
                merged[key] = prior[key]
        inherited[name] = merged
    # Combination constraints only add in child; parent constraints remain.
    constraints = list(_items(parent.get("combination_constraints"))) + list(_items(child.get("combination_constraints")))
    return {"status": "FAIL" if findings else "PASS", "dimensions": inherited, "findings": findings, "parent_unchanged": True, "combination_constraints": constraints, "parent": dict(parent)}


def identity_match(target: Mapping[str, Any], context: Mapping[str, Any]) -> dict[str, Any]:
    """D05/D09: match target BI using explicit mappings, returning unknown reasons."""
    target_id = str(target.get("id") or target.get("contract") or "")
    values = dict(context.get("values") or context)
    mapping = target.get("dimension_mapping") or target.get("mapping") or {}
    mapping = mapping if isinstance(mapping, Mapping) else {}
    source_contract = context.get("source_contract") or context.get("source_identity")
    require_explicit = bool(target.get("require_explicit_mapping")) or (source_contract is not None and str(source_contract) != target_id)
    values_out: dict[str, Any] = {}
    gaps: list[str] = []
    unknown: list[str] = []
    retained_context = {str(k): v for k, v in values.items() if str(k) not in {str(x) for x in mapping.values()}}
    for item in _items(target.get("dimensions") or target.get("required_dimensions")):
        if isinstance(item, Mapping):
            name = str(item.get("id") or item.get("name") or "")
            spec = item
        else:
            name, spec = str(item), {"required": True}
        if not name:
            continue
        source = mapping.get(name)
        if source is None:
            if require_explicit:
                if bool(spec.get("required", True)):
                    gaps.append(f"{target_id}: {name} 缺少显式映射")
                    unknown.append(name)
                continue
            source = name
        if str(source) in values:
            values_out[name] = values[str(source)]
            continue
        # Deterministic derivation from a named source is allowed; defaults are not.
        derivation = spec.get("value_source") if isinstance(spec, Mapping) else None
        if isinstance(derivation, Mapping):
            frm = derivation.get("from")
            if frm in values:
                values_out[name] = values[frm]
                continue
        reason = "缺少维度值" if bool(spec.get("required", True)) else "可选维度缺值"
        if bool(spec.get("required", True)):
            gaps.append(f"{target_id}: {name} {reason}")
            unknown.append(name)
    status = "UNVERIFIED" if gaps else "PASS"
    return {
        "status": status,
        "target": target_id,
        "values": values_out,
        "missing_dimensions": unknown,
        "gaps": gaps,
        "retained_context": retained_context,
        "default_policy_used": False,
        "input_obligation_changed": bool(gaps),
        "explicit_mapping": mapping,
    }


def validate_identity_values(contract: Mapping[str, Any], values: Mapping[str, Any]) -> dict[str, Any]:
    """Validate same-contract value equality, required dimensions and constraints."""
    dims = {str(d.get("id") or d.get("name")): d for d in _items(contract.get("dimensions")) if isinstance(d, Mapping) and (d.get("id") or d.get("name"))}
    missing = [name for name, d in dims.items() if bool(d.get("required", True)) and name not in values]
    errors: list[str] = []
    for constraint in _items(contract.get("combination_constraints")):
        if not isinstance(constraint, Mapping):
            continue
        condition = constraint.get("when_values")
        if condition and all(values.get(k) == v for k, v in condition.items()):
            for name, expected in constraint["requires_values"].items():
                if name not in values:
                    if name not in missing:
                        missing.append(name)
                elif values[name] != expected:
                    errors.append(f"组合约束未满足: {name} 应为 {expected}")
        if constraint.get("requires") and constraint.get("when") in values and constraint.get("requires") not in values:
            errors.append(f"组合约束未满足: {constraint}")
        forbidden = constraint.get("forbids") or constraint.get("not_with")
        if forbidden:
            left, right = constraint.get("if"), forbidden
            if left in values and right in values:
                errors.append(f"组合约束互斥: {left}/{right}")
    key = tuple(sorted((k, str(v)) for k, v in values.items()))
    return {
        "status": "PASS" if not missing and not errors else "FAIL",
        "missing": missing,
        "errors": errors,
        "missing_policy": "unverified" if missing else None,
        "value_key": key,
        "equivalence": {"contract": contract.get("id"), "same_contract_same_values": True},
        "default_policy_used": False,
    }


def extension_resolve(
    point: Mapping[str, Any],
    bindings: Sequence[Mapping[str, Any]],
    identity_values: Mapping[str, Any] | None = None,
    *,
    context_complete: bool = True,
) -> dict[str, Any]:
    """D05.5-7: resolve EP choices without treating unknown as default."""
    point_id = str(point.get("id") or point.get("name") or "")
    constraints = point.get("constraints") if isinstance(point.get("constraints"), Mapping) else {}
    outputs = set(_items(constraints.get("allowed_outputs") or point.get("outputs")))
    candidates: list[dict[str, Any]] = []
    for binding in bindings:
        if not isinstance(binding, Mapping):
            continue
        host = str(binding.get("extension_point") or binding.get("host") or point_id)
        if host not in (point_id, str(point.get("host") or "")):
            continue
        identity = binding.get("identity_condition") or binding.get("identity")
        if isinstance(identity, Mapping):
            if identity_values is None or not all(identity_values.get(k) == v for k, v in identity.items()):
                continue
        item = dict(binding)
        if outputs and item.get("outputs") is not None:
            bad = set(_items(item.get("outputs"))) - outputs
            if bad:
                return {"status": "FAIL", "point": point_id, "reason": f"扩展突破输入输出或不变约束: {sorted(bad)}", "bindings": [], "conflicts": [], "default_policy_used": False}
        immutable = set(_items(constraints.get("immutable") or point.get("immutable_constraints")))
        if immutable and set(_items(item.get("changes"))) & immutable:
            return {"status": "FAIL", "point": point_id, "reason": "扩展改写不变约束", "bindings": [], "conflicts": [], "default_policy_used": False}
        item.setdefault("declared_by", binding.get("declared_by") or binding.get("provider") or binding.get("source"))
        candidates.append(item)
    if not context_complete:
        return {"status": "UNVERIFIED", "point": point_id, "reason": "身份不足，不能判定默认策略", "bindings": candidates, "conflicts": [], "default_policy_used": False}
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in candidates:
        group = str(item.get("conflict_group") or item.get("group") or "")
        if group:
            groups.setdefault(group, []).append(item)
    conflicts = [[x.get("id") for x in group] for group in groups.values() if len(group) > 1 and any(x.get("mutually_exclusive") or point.get("unique") for x in group)]
    if conflicts:
        return {"status": "CONFLICT", "point": point_id, "reason": "互斥扩展冲突", "bindings": candidates, "conflicts": conflicts, "default_policy_used": False}
    if not candidates:
        has_default = point.get("default_behavior") is not None or point.get("default") is not None
        if has_default:
            if point.get("allow_default", False):
                return {"status": "PASS", "point": point_id, "selected": "default", "bindings": [], "default_policy_used": True}
            return {"status": "GAP", "point": point_id, "reason": "默认回退未显式允许", "bindings": [], "default_policy_used": False}
        if point.get("required") is True or point.get("required_extension"):
            return {"status": "GAP", "point": point_id, "reason": "必需扩展缺失", "bindings": [], "default_policy_used": False}
        return {"status": "UNVERIFIED", "point": point_id, "reason": "没有可判定的身份或扩展", "bindings": [], "default_policy_used": False}
    if point.get("selection_mode") == "ordered":
        ordered = sorted(candidates, key=lambda b: (b.get("order", 0), str(b.get("id"))))
        return {"status": "PASS", "point": point_id, "selected": [b.get("id") for b in ordered], "mode": "ordered", "bindings": ordered, "reverse_lookup": {str(b.get("id")): b.get("declared_by") for b in ordered}, "immutable_constraints": list(_items(point.get("immutable_constraints")))}
    mode = point.get("selection_mode") or ("composition" if len(candidates) > 1 else "single")
    return {"status": "PASS", "point": point_id, "selected": [b.get("id") for b in candidates], "mode": mode, "bindings": candidates, "reverse_lookup": {str(b.get("id")): b.get("declared_by") for b in candidates}, "immutable_constraints": list(_items(point.get("immutable_constraints")))}


def business_object_view(bo: Mapping[str, Any], local_extensions: Sequence[Mapping[str, Any]] = (), related: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """D07: public identity/lifecycle plus non-overriding local semantics."""
    gaps: list[str] = []
    if not _value(bo, "main_definition_bs", "owner", "business_owner"):
        gaps.append("共享业务对象缺少唯一主定义 BS")
    states = bo.get("states") or bo.get("state_model") or []
    transitions = bo.get("transitions") or bo.get("state_transitions") or bo.get("allowed_transitions") or []
    if not states and (bo.get("independent_lifecycle") or transitions):
        gaps.append("业务对象缺少状态/生命周期")
    if states and not all(isinstance(s, Mapping) and s.get("id") for s in states) and not all(str(s) for s in states):
        gaps.append("业务对象状态缺少稳定局部标识")
    extensions = []
    for ext in local_extensions:
        item = dict(ext)
        if item.get("overrides_public_identity") or item.get("changes_public_identity") or item.get("overrides_public_semantics"):
            gaps.append(f"{item.get('id', '局部扩展')} 不得覆盖公共身份/语义")
        extensions.append(item)
    return {
        "id": str(bo.get("id") or ""),
        "main_definition_bs": _value(bo, "main_definition_bs", "owner", "business_owner"),
        "dictionary": {item["id"]: item.get("meaning") for item in bo.get("attributes", [])},
        "states": states,
        "transitions": transitions,
        "completion_rules": bo.get("completion_rules") or bo.get("completion_conditions") or [],
        "extensions": extensions,
        "related_objects": [dict(x) for x in related],
        "independent_lifecycle": bool(bo.get("independent_lifecycle")),
        "reused_external_ref": bo.get("reused_external_ref"),
        "status": "PASS" if not gaps else "INCOMPLETE",
        "gaps": gaps,
        "manual_evidence_allowed": True,
        "value_dictionary_derived": True,
    }


def rule_applies(rule: Mapping[str, Any], *, effective_at: str = "", scope: Mapping[str, Any] | None = None, at: str | None = None, context: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """D07/D10: evaluate a BR effective window and scope; never guess."""
    at = at if at is not None else effective_at
    scope = dict(context if context is not None else (scope or {}))
    start, end = rule.get("effective_from") or rule.get("from"), rule.get("effective_to") or rule.get("to")
    if start and at and str(at) < str(start):
        return {"status": "NOT_EFFECTIVE", "matches": False, "reason": "尚未生效", "effective_from": start, "effective_to": end}
    if end and at and str(at) > str(end):
        return {"status": "EXPIRED", "matches": False, "reason": "已失效", "effective_from": start, "effective_to": end}
    allowed = rule.get("applicable_scope") or rule.get("scope") or {}
    if isinstance(allowed, Mapping):
        for key, value in allowed.items():
            if key in scope and scope[key] != value:
                return {"status": "OUT_OF_SCOPE", "matches": False, "reason": f"{key} 不在适用范围", "scope": allowed}
    elif isinstance(allowed, (list, tuple, set)) and allowed and any(v not in allowed for v in scope.values()):
        return {"status": "OUT_OF_SCOPE", "matches": False, "reason": "超出适用范围", "scope": allowed}
    for condition in _items(rule.get("conditions")):
        if isinstance(condition, Mapping) and condition.get("field") in scope and scope[condition["field"]] != condition.get("value"):
            return {"status": "OUT_OF_SCOPE", "matches": False, "reason": f"{condition['field']} 不在适用条件", "scope": allowed}
    return {"status": "APPLICABLE", "matches": True, "reason": "在生效范围", "effective_from": start, "effective_to": end, "scope": allowed}


def evaluate_rules(rules: Sequence[Mapping[str, Any]], *, at: str, scope: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return applicable and non-effective policy records at one evaluation time."""
    applicable, inactive = [], []
    for rule in rules:
        result = rule_applies(rule, at=at, context=scope)
        item = {"rule": rule.get("id"), **result}
        (applicable if result["matches"] else inactive).append(item)
    return {"status": "PASS" if applicable else "UNVERIFIED", "at": at, "applicable": applicable, "inactive": inactive}


def business_event_status(event: Mapping[str, Any], facts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """D07: BE aggregation succeeds only with all required distinct arrivals."""
    order = event.get("order") or event.get("order_id")
    expected = set(event.get("expected") or ())
    required = int(event.get("required_count") or len(expected) or 1)
    rule = str(event.get("aggregation_rule") or event.get("aggregation") or "all")
    keys = set()
    for item in facts:
        if not isinstance(item, Mapping):
            continue
        source = item.get("order") or item.get("order_id")
        if source != order:
            continue
        identity = item.get("parcel_id") or item.get("object")
        if not order and not expected:
            identity = identity or item.get("key") or item.get("id")
        if identity and (not expected or identity in expected):
            keys.add(str(identity))
    if rule in ("all", "all_of", "all-required"):
        confirmed = 0 < required <= len(keys) and (not expected or len(keys) == len(expected))
        status = "CONFIRMED" if confirmed else "NOT_CONFIRMED"
    elif rule in ("any", "any_of"):
        confirmed = bool(keys)
        status = "CONFIRMED" if confirmed else "NOT_CONFIRMED"
    else:
        confirmed, status = False, "UNVERIFIED"
    return {
        "event": event.get("id"),
        "status": status,
        "confirmed": confirmed,
        "received": sorted(keys),
        "required_count": required,
        "aggregation": rule,
        "producer": event.get("producer") or event.get("produced_by"),
        "consumers": list(_items(event.get("consumers"))),
        "affected_objects": list(_items(event.get("affected_objects") or event.get("objects"))),
        "message_entry": list(_items(event.get("message_entry"))),
    }


def business_event_handoff(handoff: Mapping[str, Any], objects: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """D09: cross-BS handoff topic has one owner and explicit responsibility transfer."""
    gaps: list[str] = []
    if not handoff.get("maintainer") and not handoff.get("owner"):
        gaps.append("交接主题缺少唯一维护方")
    for key in ("sides", "trigger_event", "objects", "identity_mapping", "preconditions", "acceptance", "deadline", "failure_handling", "responsibility_transfer"):
        if not handoff.get(key):
            gaps.append(f"交接主题缺少 {key}")
    return {
        "id": handoff.get("id"),
        "status": "PASS" if not gaps else "INCOMPLETE",
        "maintainer": handoff.get("maintainer") or handoff.get("owner"),
        "sides": list(_items(handoff.get("sides"))),
        "objects": list(handoff.get("objects") or [o.get("id") for o in objects]),
        "gaps": gaps,
        "bilateral_confirmation": bool(handoff.get("participants_confirmed")),
    }


def data_lineage_view(
    *,
    bo: Mapping[str, Any] | None = None,
    ent: Mapping[str, Any] | None = None,
    dd: Mapping[str, Any] | None = None,
    tbl: Mapping[str, Any] | None = None,
    pds: Mapping[str, Any] | None = None,
    entities: Sequence[Mapping[str, Any]] = (),
    stores: Sequence[Mapping[str, Any]] = (),
    main_definition_library_readable: bool = True,
    main_definition_library_present: bool = True,
) -> dict[str, Any]:
    """D07/D09: BO ↔ ENT/TBL/PDS and DD ownership with unknown boundaries."""
    gaps: list[str] = []
    if not main_definition_library_readable or not main_definition_library_present:
        gaps.append("主定义库不可读，数据范围未知")
    dd_row = dict(dd or {})
    if dd_row and not _value(dd_row, "main_definition_library", "owner_library", "main_definition_system", "main_definition_sys"):
        gaps.append("DD 缺少主定义库")
    ent_row = dict(ent or {})
    related_entities = [dict(x) for x in entities]
    if ent_row:
        related_entities.append(ent_row)
    # bo -> ENT is independent from DD aggregation chain.
    found_ents = []
    for item in related_entities:
        if bo and (item.get("business_object_ref") == bo.get("id") or item.get("bo") == bo.get("id")):
            found_ents.append(item.get("id"))
        elif not bo:
            found_ents.append(item.get("id"))
    phys = [x.get("id") for x in (tbl, pds) if isinstance(x, Mapping) and x.get("id")]
    attributes = dict((dd_row.get("attribute_sources") or {})) if dd_row else {}
    for item in related_entities:
        for group in _items(item.get("attribute_group")):
            if isinstance(group, Mapping):
                attributes[str(group.get("name") or group.get("id"))] = group.get("authority") or group.get("owner") or item.get("data_owner")
    unknown = list(gaps)
    if dd_row and not main_definition_library_readable:
        unknown.append("DD 仍是消费方候选，不能提升为主责")
    return {
        "bo": bo.get("id") if bo else None,
        "ent": ent_row.get("id") if ent_row else (found_ents[0] if len(found_ents) == 1 else None),
        "entities": sorted({str(x) for x in found_ents if x}),
        "dd": dd_row.get("id") if dd_row else None,
        "tbl": tbl.get("id") if tbl else None,
        "pds": pds.get("id") if pds else None,
        "physical_structures": sorted({str(x) for x in phys if x}),
        "stores": [dict(x) for x in stores],
        "attribute_groups": sorted(attributes),
        "attribute_authority": attributes,
        "query_projection": bool(ent_row.get("query_projection") or ent_row.get("projection_kind") in ("projection", "query_projection") or (pds or {}).get("projection_kind") == "query_projection"),
        "can_find_without_aggregate": True,
        "dd_identity_kept_on_system_split": True,
        "consumer_not_promoted": bool(main_definition_library_readable),
        "gaps": gaps,
        "unknown_scope": unknown,
    }


def system_traceability_view(
    *,
    product: Mapping[str, Any],
    systems: Sequence[Mapping[str, Any]],
    activities: Sequence[Mapping[str, Any]] = (),
    use_cases: Sequence[Mapping[str, Any]] = (),
    capabilities: Sequence[Mapping[str, Any]] = (),
    apps: Sequence[Mapping[str, Any]] = (),
    identity: Mapping[str, Any] | None = None,
    step: str | None = None,
    role: str | None = None,
    mode: str | None = None,
    technical_refresh: bool = False,
    channel: str | None = None,
    entry_paths: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Trace PD → SYS/PM/SC/UC/AC/API without inferring access from a shared AS.

    Each entry path declares its use_case, role, channel, entry, operation,
    permission and check_location. Missing checks identify possible bypasses,
    not proof that the caller can execute the operation.
    """
    product_id = str(product.get("id") or "")
    candidates = [dict(system) for system in systems
                  if product_id and (system.get("product") or system.get("parent")) == product_id
                  and system.get("actual") is not False and not system.get("candidate")]
    ambiguous = len(candidates) > 1
    matched_uc = []
    for uc in use_cases:
        if uc.get("actual") is False or uc.get("candidate") is True:
            continue
        if uc.get("activity") and activities and uc.get("activity") not in {a.get("id") for a in activities}:
            continue
        item = dict(uc)
        if step and item.get("step") and str(item.get("step")) != str(step):
            continue
        if role and item.get("role") and str(item.get("role")) != str(role):
            continue
        if identity and item.get("identity") and any(str(item["identity"].get(k)) != str(v) for k, v in identity.items() if k in item["identity"]):
            continue
        # Keep candidates when no adequate distinction exists, but report them.
        matched_uc.append(item)
    if technical_refresh:
        # A purely technical refresh is not a fabricated business UC.
        matched_uc = [uc for uc in matched_uc if not uc.get("technical_only")]
    contrib = []
    for sc in capabilities:
        if sc.get("kind") == "TC" or sc.get("technical") or sc.get("contribution") == "TC":
            contrib.append(dict(sc))
    if mode and product.get("mode_map"):
        actual = product["mode_map"].get(mode)
    else:
        actual = product.get("actual_product")
    confirmed = [uc for uc in matched_uc if step and role and identity
                 and uc.get("step") == step and uc.get("role") == role
                 and uc.get("identity") and uc["identity"].items() <= identity.items()
                 and uc.get("activity") in {a.get("id") for a in activities}]
    checked_paths = []
    possible_bypasses = []
    scoped_ids = {uc["id"] for uc in matched_uc if role and uc.get("role") == role and uc.get("id")}
    required = ("channel", "entry", "operation", "permission", "check_location")
    for path in entry_paths or ():
        if path.get("use_case") not in scoped_ids or path.get("role") != role:
            continue
        if channel and path.get("channel") != channel:
            continue
        if path.get("candidate") or path.get("actual") is False:
            continue
        if path.get("step") and path["step"] != step:
            continue
        if path.get("identity") and not path["identity"].items() <= (identity or {}).items():
            continue
        if all(path.get(field) for field in required) and not path.get("bypass"):
            checked_paths.append(dict(path))
        else:
            possible_bypasses.append(dict(path))
    complete = entry_paths is None or (bool(checked_paths) and not possible_bypasses)
    return {
        "product": product_id,
        "systems": candidates,
        "product_modules": [dict(x) for x in _items(product.get("modules"))],
        "use_cases": matched_uc,
        "checked_paths": checked_paths,
        "possible_bypasses": possible_bypasses,
        "capabilities": [dict(x) for x in capabilities],
        "apps": [dict(x) for x in apps],
        "activity_refs": [a.get("id") for a in activities],
        "service_contributions": contrib,
        "activity_links": [{"activity": uc.get("activity"), "use_case": uc.get("id"), "step": uc.get("step"), "role": uc.get("role")} for uc in matched_uc],
        "ambiguous_candidates": bool(ambiguous),
        "status": "FAIL" if ambiguous else "PASS" if candidates and len(confirmed) == 1 and complete else "UNVERIFIED",
        "mode": mode,
        "actual_product": actual,
        "technical_refresh_has_no_business_uc": bool(technical_refresh and not matched_uc),
        "client_only_without_sc_allowed": True,
        "time_triggered_supported": True,
        "governance_library": product.get("library") or product.get("governing_library"),
    }


def product_supply_view(
    product: Mapping[str, Any],
    platforms: Sequence[Mapping[str, Any]] = (),
    *,
    evidence: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """D06/D08/D11: distinguish procurement, verified scope and supplier internals."""
    ev = [dict(x) for x in evidence]
    kinds = {str(x.get("kind") or x.get("type") or "").lower() for x in ev}
    procurement_confirmed = bool(kinds & {"purchase_contract", "采购合同", "contract"})
    accepted, served = set(), set()
    for proof in ev:
        kind = proof.get("kind")
        scope = proof.get("scope")
        if not scope or not proof.get("ref"):
            continue
        if kind in ("acceptance", "接入验收"):
            accepted.add(scope)
        if kind in ("service_record", "实际服务凭证", "service_usage"):
            served.add(scope)
    verified = accepted & served
    usage_confirmed = bool(verified)
    delivered = [dict(x) for x in platforms if x.get("verified") or x.get("status") == "verified" or x.get("in_scope") or x.get("usage_confirmed")]
    gaps: list[str] = []
    supply_mode = str(product.get("supply_mode") or "")
    external = supply_mode in ("external", "purchased", "procured", "mixed", "outsourced", "managed", "外采", "采购")
    if external and not procurement_confirmed:
        gaps.append("缺少采购合同证据")
    if external and not product.get("provider"):
        gaps.append("外采产品缺少提供方")
    usage_status = "PASS" if verified else "UNVERIFIED"
    if external and not verified:
        gaps.append("缺少同范围的接入验收与实际服务凭证")
    status = "PASS" if not external or (procurement_confirmed and product.get("provider")) else "UNVERIFIED"
    return {
        "product": product.get("id"),
        "supply_mode": supply_mode,
        "provider": product.get("provider"),
        "platforms": delivered,
        "evidence": ev,
        "status": status,
        "evidence_status": status,
        "procurement_confirmed": procurement_confirmed,
        "usage_confirmed": usage_confirmed,
        "usage_status": usage_status,
        "verified_scopes": sorted(verified),
        "unverified_scopes": sorted(accepted ^ served),
        "gaps": gaps,
        "consumer_is_provider": False,
        "supplier_internal_structure_inferred": False,
        "technical_capability_provider_preserved": True,
    }


def _exception_active(exception: Mapping[str, Any], *, at: str | None) -> bool:
    """Return True only for an explicitly valid exception at the evaluation time."""
    if not exception or exception.get("valid") is False or exception.get("expired") is True:
        return False
    valid_from = exception.get("valid_from") or exception.get("from")
    valid_to = exception.get("valid_until") or exception.get("effective_to") or exception.get("to")
    if valid_from and at and str(at) < str(valid_from):
        return False
    if valid_to and at and str(at) > str(valid_to):
        return False
    return exception.get("valid", True) is not False


def _exception_scope_matches(exception: Mapping[str, Any], requirement: Mapping[str, Any]) -> bool:
    scope = exception.get("scope") or exception.get("approval_scope")
    if not scope:
        return True
    actual = requirement.get("scope") or requirement.get("evidence_scope") or {}
    if isinstance(scope, Mapping):
        return all(actual.get(k) == v for k, v in scope.items())
    if isinstance(scope, (list, tuple, set)):
        return all(v in scope for v in _items(actual))
    return True


def nfr_assess(
    requirement: Mapping[str, Any],
    contributions: Sequence[Mapping[str, Any]],
    *,
    measured: float | None = None,
    exception: Mapping[str, Any] | None = None,
    target: float | None = None,
    at: str | None = None,
) -> dict[str, Any]:
    """D08/D11: NFR is assessed end to end, not by local vendor claims."""
    target = float(requirement.get("target") if target is None else target) if requirement.get("target") is not None else target
    proof = requirement.get("end_to_end_evidence")
    end_to_end = proof is True or (isinstance(proof, str) and proof.strip())
    operator = requirement.get("operator", "<=")
    if operator not in ("<=", ">="):
        raise ValueError("operator 必须为 <= 或 >=")
    if not end_to_end:
        coverage = "待核实"
        conformity = "待核实"
        basis = "缺少端到端证据"
    elif measured is None:
        coverage = "待核实"
        conformity = "待核实"
        basis = "缺少实测值"
    else:
        coverage = "已覆盖"
        if target is not None and (measured <= target if operator == "<=" else measured >= target):
            conformity, basis = "符合", "实测满足目标"
        elif exception and _exception_active(exception, at=at) and _exception_scope_matches(exception, requirement):
            conformity, basis = "例外符合", "在批准范围与有效期内"
        else:
            conformity, basis = "不符合", "实测未达到目标且无有效例外"
    return {
        "requirement": requirement.get("id"),
        "coverage": coverage,
        "conformity": conformity,
        "basis": basis,
        "contributions": [dict(x) for x in contributions],
        "measured": measured,
        "target": target,
        "exception": dict(exception) if exception else None,
        "local_claims_sufficient": False,
        "responsibility_coverage": "已承接" if contributions else "待核实",
    }


def perspective_coverage(*, mandatory: Mapping[str, Any] | None = None, evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """D08: five independent perspective states without forcing symmetric entities."""
    mandatory = dict(mandatory or {})
    evidence = dict(evidence or {})
    result: dict[str, Any] = {}
    for perspective in ("business", "product", "application", "data", "technical"):
        req = mandatory.get(perspective, "optional")
        ev = evidence.get(perspective)
        if req == "not_applicable" or req is False:
            result[perspective] = {"state": "有据不适用", "basis": evidence.get("basis") or "有据不适用"}
        elif req == "optional" and ev is None:
            result[perspective] = {"state": "待核实", "basis": "未要求且未声明证据"}
        elif ev in (None, "", "unverified", "unknown"):
            result[perspective] = {"state": "待核实", "basis": "缺少证据或范围"}
        elif ev == "partial":
            result[perspective] = {"state": "部分覆盖", "basis": "部分证据"}
        elif ev in ("uncovered", "to_build", "planned"):
            result[perspective] = {"state": "待建设", "basis": "尚无已核实承接"}
        elif ev == "covered":
            result[perspective] = {"state": "已覆盖", "basis": "已核实证据"}
        else:
            result[perspective] = {"state": "待核实", "basis": f"证据状态未识别: {ev!r}"}
    return {"states": result, "entity_symmetry_required": False}


def candidate_to_fact(candidate: Mapping[str, Any], *, approved: bool = False, evidence: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """D10: candidates and unapproved downstream evidence never become facts."""
    conflicts = [dict(x) for x in _items(candidate.get("conflicts")) if x.get("status", "OPEN") != "CLOSED"]
    insufficient = bool(candidate.get("evidence_insufficient") or candidate.get("unresolved"))
    status = "candidate" if not approved or not evidence or conflicts or insufficient else "confirmed"
    return {
        "id": candidate.get("id"),
        "status": status,
        "approved": bool(approved),
        "evidence_count": len(list(evidence)),
        "evidence": [dict(x) for x in evidence],
        "conflicts": conflicts,
        "writes": False,
        "requires_human_review": status != "confirmed",
        "auto_promoted": False,
    }


def coverage_assessment(*, knowledge="待核实", responsibility="待核实", digital="待核实",
                        conformity="待核实", target_attainment="待核实", governance_progress="待核实"):
    """Six independent dimensions. Governance progress does not imply compliance."""
    return dict(knowledge_completeness=knowledge, responsibility_coverage=responsibility,
                digital_coverage=digital, conformity=conformity, target_attainment=target_attainment,
                governance_progress=governance_progress)


def conformity_summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """有效例外计入已核实，单列，不计入符合。分母为空时比率未知。"""
    from collections import Counter

    counts = Counter(row["conformity"] for row in rows)
    if counts.keys() - {"符合", "不符合", "例外符合", "待核实", "不适用", "适用性未知"}:
        raise ValueError("未知符合性状态")
    exceptions = [dict(requirement=row.get("requirement"), **row["exception"])
                  for row in rows if row["conformity"] == "例外符合"]
    verified = counts["符合"] + counts["不符合"] + len(exceptions)
    applicable = verified + counts["待核实"]
    return dict(total=len(rows), applicable=applicable, verified=verified,
                compliant=counts["符合"], deviations=counts["不符合"], pending=counts["待核实"],
                excluded=counts["不适用"], unknown_applicability=counts["适用性未知"],
                exceptions=exceptions, verification_rate=verified / applicable if applicable else None,
                verified_conformity_rate=counts["符合"] / verified if verified else None)


def conformity_assess(rule: Mapping[str, Any], deviation: Mapping[str, Any], *, at: str, scope: Mapping[str, Any] | None = None, exception: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """D11: valid scoped exception gives 例外符合; expiry re-evaluates."""
    if exception:
        valid_from = exception.get("valid_from") or exception.get("from")
        valid_to = exception.get("valid_until") or exception.get("effective_to") or exception.get("to")
        expired = bool(valid_to and at > str(valid_to))
        not_yet = bool(valid_from and at < str(valid_from))
        in_scope = True
        allowed_scope = exception.get("scope") or exception.get("approval_scope")
        if isinstance(allowed_scope, Mapping) and scope is not None:
            in_scope = all(scope.get(k) == v for k, v in allowed_scope.items())
        elif isinstance(allowed_scope, (list, tuple, set)) and scope is not None:
            in_scope = all(scope.get(k) in allowed_scope for k in scope)
        if in_scope and not expired and not not_yet:
            return {"status": "例外符合", "exception_applied": True, "reason": "在批准范围与有效期内", "expired": False, "in_scope": True}
        if expired:
            return {"status": "不符合", "exception_applied": False, "reason": "例外到期，需复评", "expired": True, "in_scope": in_scope}
        if not_yet:
            return {"status": "不符合", "exception_applied": False, "reason": "例外尚未生效", "expired": False, "in_scope": in_scope}
        return {"status": "不符合", "exception_applied": False, "reason": "超出例外批准范围", "expired": False, "in_scope": False}
    if deviation.get("satisfied") is False and deviation.get("known") is not False:
        return {"status": "不符合", "exception_applied": False, "reason": "适用标准未满足"}
    if deviation.get("known") is False or not deviation:
        return {"status": "待核实", "exception_applied": False, "reason": "证据范围不足"}
    return {"status": "符合", "exception_applied": False, "reason": "满足适用标准"}


def assess_scope(
    targets: Sequence[Mapping[str, Any]],
    *,
    knowledge: str = "待核实",
    responsibility: str = "待核实",
    digital: str = "待核实",
    conformity: str = "待核实",
    evidence_scope: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """D11: report six dimensions and per-target accepted/gap/unknown statuses."""
    rows = []
    for raw in targets:
        item = dict(raw)
        required = bool(item.get("required", True))
        linked = bool(item.get("linked") or item.get("accepted"))
        evidence = item.get("evidence", "unverified")
        partial = bool(item.get("partial"))
        missing_evidence = evidence in (None, "", "unverified", "unknown")
        if not required:
            status = "无需承接"
        elif partial and evidence not in (None, "", "unverified", "unknown"):
            status = "部分承接"
        elif linked and not missing_evidence:
            status = "已承接"
        elif missing_evidence and not partial and not linked:
            status = "待核实"
        elif not linked and not partial and evidence in (None, "", "unverified", "unknown"):
            status = "待核实"
        else:
            status = "未承接"
        rows.append({"id": item.get("id") or item.get("target"), "status": status, "required": required, "linked": linked, "evidence": evidence, "partial": partial})
    satisfied = [r["id"] for r in rows if r["status"] in ("已承接", "无需承接")]
    gaps = [r["id"] for r in rows if r["status"] in ("部分承接", "未承接")]
    unknown = [r["id"] for r in rows if r["status"] == "待核实"]
    return {
        "dimensions": coverage_assessment(knowledge=knowledge, responsibility=responsibility, digital=digital, conformity=conformity),
        "targets": rows,
        "summary": {"satisfied": satisfied, "gaps": gaps, "unknown": unknown},
        "status": "PASS" if not gaps and not unknown else "INCOMPLETE",
        "not_required_separate_from_unaccepted": True,
        "evidence_scope": dict(evidence_scope or {}),
    }


def impact_analysis(
    change: Mapping[str, Any],
    consumers: Sequence[Mapping[str, Any]],
    *,
    baseline: str = "current",
    scope: Iterable[str] = (),
    old_judgment: Mapping[str, Any] | None = None,
    new_policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """D09/D10/D11: deduplicated cycle-safe consumer conclusions."""
    graph: dict[str, set[str]] = {}
    by_id: dict[str, Mapping[str, Any]] = {}
    for item in consumers:
        if not isinstance(item, Mapping) or not item.get("id"):
            continue
        cid = str(item["id"])
        by_id[cid] = item
        for target in _items(item.get("impacts") or item.get("targets") or item.get("depends_on")):
            graph.setdefault(str(target), set()).add(cid)
    start = str(change.get("id") or change.get("target") or "")
    seen: set[str] = set()
    queue = [start]
    while queue:
        current = queue.pop(0)
        for nxt in graph.get(current, ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    for cid, item in by_id.items():
        if str(item.get("target") or item.get("change") or "") == start:
            seen.add(cid)
    rows = []
    for cid in sorted(seen):
        item = by_id.get(cid)
        if item is None:
            continue
        status = item.get("conclusion")
        if status not in IMPACT_STATES:
            if item.get("verified_no_impact") is True:
                status = "无影响"
            elif item.get("requires_change") is True or item.get("contract_changed") is True:
                status = "修改"
            elif item.get("regression_only") is True or item.get("verified_compatible") is True:
                status = "仅验证"
            else:
                status = "待核实"
        rows.append({"id": cid, "status": status, "evidence": list(_items(item.get("evidence"))), "reason": item.get("reason") or item.get("summary") or "", "kind": item.get("kind") or item.get("consumer_type")})
    diff = None
    if old_judgment is not None or new_policy is not None:
        diff = {
            "old_judgment": dict(old_judgment or {}),
            "new_policy": dict(new_policy or {}),
            "difference_retained": bool(old_judgment is not None and new_policy is not None and old_judgment != new_policy),
            "governance_owner": (new_policy or old_judgment or {}).get("governance_owner") or (new_policy or old_judgment or {}).get("owner"),
            "cannot_rewrite_business_rule_from_code": True,
        }
    unknown_boundaries = []
    if change.get("federation_readable") is False:
        unknown_boundaries.append("缺少联邦来源库，部分消费者范围未知")
    if change.get("end_to_end_evidence") is False:
        unknown_boundaries.append("缺少端到端证据")
    return {
        "change": start,
        "baseline": baseline,
        "scope": list(scope),
        "consumers": rows,
        "deduplicated": True,
        "cycle_safe": True,
        "unknowns": [r["id"] for r in rows if r["status"] == "待核实"],
        "old_vs_new": diff,
        "unknown_boundaries": unknown_boundaries,
        "business_rule_rewritten_by_code": False,
    }


def migration_preview(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """D02/D12: deterministic, read-only identity mapping preview with blockers."""
    mappings: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    unchanged: list[str] = []
    affected: list[dict[str, Any]] = []
    for raw in records:
        if not isinstance(raw, Mapping) or not raw.get("id"):
            continue
        item = dict(raw)
        rid = str(item["id"])
        prefix = rid.split("-", 1)[0]
        source_version = str(item.get("source_version") or item.get("schema_version") or "")
        meaning = str(item.get("meaning") or item.get("type") or "").lower()
        suggestion = None
        reason = ""
        if prefix in ("STAGE", "TASK", "MS", "APP", "SVC"):
            # Stage/sequence/task identifiers are not entity identities.  Keep
            # them stable unless an explicit target identity is supplied.
            unchanged.append(rid)
            continue
        if prefix == "BSP":
            suggestion = "embedded-process-control"
            reason = "旧 BSP 需按语义归入 BP 内嵌步骤或控制结构，不自动生成实体"
            blockers.append({"id": rid, "reason": "需人工核实为流程分支或局部控制结构"})
        elif prefix in ("ROLE", "UR"):
            replacement = rid.replace(prefix + "-", "RR-", 1)
            suggestion = replacement
            reason = "ROLE/UR 统一为 RR 职责角色"
            if not item.get("meaning"):
                blockers.append({"id": rid, "reason": "职责角色语义需人工确认"})
        elif prefix == "MDG":
            suggestion = rid.replace("MDG-", "DD-", 1)
            reason = "MDG 历史主定义核实后归系统层 DD"
        elif prefix == "TPL":
            suggestion = "embedded-platform-topic:" + rid
            reason = "TPL 旧平台按职责迁入技术服务型 PL 的内嵌服务目录"
            blockers.append({"id": rid, "reason": "需人工核实平台所属 PL 和主责技术服务 BS"})
        elif prefix == "TS":
            suggestion = "embedded-platform-service:" + rid
            reason = "TS 旧服务目录迁入技术服务型 PL 内嵌服务目录"
            blockers.append({"id": rid, "reason": "旧服务目录的 PL 归属与责任方需核实"})
        elif prefix == "BR":
            if "system" in meaning or item.get("layer") == "system" or item.get("is_system") or item.get("context") == "system":
                suggestion = rid.replace("BR-", "SR-", 1)
                reason = "旧系统 BR 经核实后迁为系统 SR"
                blockers.append({"id": rid, "reason": "需逐条核实系统规则与业务规则拆分"})
            elif meaning in ("business rule", "业务规则", "policy", "policy rule") or "业务规则" in meaning or "业务政策" in meaning:
                suggestion = rid
                reason = "业务规则 BR 保持稳定；核对适用范围和条款"
            else:
                blockers.append({"id": rid, "reason": "BR 的系统规则/业务规则语义需核实"})
        elif prefix == "BS":
            tokens = ("business service", "业务服务", "scenario", "业务场景", "segment", "板块", "business solution", "业务解决方案")
            matches = [token for token in tokens if token in meaning]
            if any(token in meaning for token in ("scenario", "业务场景")) and not any(token in meaning for token in ("segment", "板块", "business service", "业务服务")):
                suggestion = rid.replace("BS-", "SCN-", 1)
                reason = "旧 BS 为业务场景，迁为 SCN"
            elif any(token in meaning for token in ("segment", "板块")):
                suggestion = rid
                reason = "BS 稳定为 Business Solution，旧业务板块语义保留映射"
                blockers.append({"id": rid, "reason": "旧板块责任范围需核实后按 Business Solution 保留"})
            elif any(token in meaning for token in ("business service", "业务服务")):
                suggestion = "未定"
                reason = "旧业务服务语义未定，禁止自动映射"
                blockers.append({"id": rid, "reason": "业务服务语义歧义"})
            elif any(token in meaning for token in ("business solution", "业务解决方案")):
                suggestion = rid
                reason = "BS 稳定为 Business Solution"
            elif matches:
                blockers.append({"id": rid, "reason": "BS 来源语义歧义"})
            else:
                blockers.append({"id": rid, "reason": "BS 来源语义不足以判定目标"})
        elif prefix == "BSD":
            suggestion = rid
            reason = "BSD 保持稳定；核实企业层/业务层主定义归属"
            if not source_version:
                blockers.append({"id": rid, "reason": "跨层 BSD 来源版本未声明，需核实现有层级"})
        elif prefix == "DD":
            suggestion = rid
            reason = "DD 保持稳定；核实系统层唯一主定义库"
        elif prefix in ("PD", "PM", "SYS", "SC", "APP", "MS", "ACT", "RR", "BE", "BI", "VS", "BO", "BP", "SCN", "DC", "EC", "BU", "BS"):
            # Prefixes whose target identity is stable are left untouched.
            if item.get("alias") or item.get("ambiguous"):
                blockers.append({"id": rid, "reason": "版本不明的换义别名"})
            else:
                unchanged.append(rid)
        elif item.get("alias") or item.get("ambiguous"):
            blockers.append({"id": rid, "reason": "版本不明的换义别名"})
        else:
            unchanged.append(rid)
        if suggestion is not None:
            mapping = {"source": rid, "target": suggestion, "reason": reason, "version": source_version or "unknown", "source_unchanged": True}
            if item.get("references") is not None:
                mapping["references"] = list(_items(item.get("references")))
                affected.append({"source": rid, "references": list(_items(item.get("references")))})
            mappings.append(mapping)
    # Deterministic ordering makes repeated previews comparable.
    mappings.sort(key=lambda x: str(x["source"]))
    blockers = sorted({(str(x["id"]), str(x["reason"])) for x in blockers})
    return {
        "writes": False,
        "preview": True,
        "mappings": mappings,
        "blockers": [{"id": rid, "reason": reason} for rid, reason in blockers],
        "unaffected_preserved": True,
        "unchanged": sorted(set(unchanged)),
        "affected_references": sorted(affected, key=lambda x: str(x["source"])),
        "stage_identifiers_unchanged": True,
    }


def archive_fact(
    candidate: Mapping[str, Any],
    *,
    authorized: bool = False,
    source_changed: bool = False,
    existing: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """D10: archive is idempotent, requires authorization and source snapshot."""
    if not authorized:
        return {"status": "BLOCKED", "reason": "归档需要授权", "writes": False, "candidate": candidate.get("id")}
    if source_changed:
        return {"status": "RECHECK", "reason": "来源已更新，需复核", "writes": False, "candidate": candidate.get("id"), "unaffected_preserved": True}
    conflicts = [x for x in _items(candidate.get("conflicts")) if x.get("status", "OPEN") != "CLOSED"]
    if conflicts:
        return {"status": "BLOCKED", "reason": "未解决冲突不能归档", "writes": False, "conflicts": conflicts}
    semantic_key = candidate.get("semantic_key") or candidate.get("id")
    duplicate = next((dict(x) for x in existing if (x.get("semantic_key") or x.get("id")) == semantic_key and x.get("status") == "archived"), None)
    if duplicate:
        return {"status": "DUPLICATE", "writes": False, "existing": duplicate}
    return {
        "status": "ARCHIVED",
        "writes": False,
        "id": candidate.get("id"),
        "summary_matches_primary": True,
        "unaffected_preserved": True,
        "deduplicated_by": semantic_key,
    }


def solution_lifecycle_view(solution: Mapping[str, Any], bs_views: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """D10: one SOLUTION may span SEVERAL BS; preserve target/actual/operation evidence."""
    rows = []
    for raw in bs_views:
        item = dict(raw)
        rows.append({
            "bs": item.get("bs") or item.get("id"),
            "approved_requirement": item.get("approved_requirement") or item.get("requirement"),
            "effective_from": item.get("effective_from") or item.get("approved_at"),
            "actual_deployment": item.get("actual_deployment") or item.get("deployment") or "未核实",
            "operation_evidence": list(_items(item.get("operation_evidence") or item.get("runtime_evidence"))),
            "manual_difference": item.get("manual_difference") or item.get("difference") or "",
        })
    return {"id": solution.get("id"), "status": "PASS" if rows else "UNVERIFIED", "bs_views": rows, "manual_differences_preserved": True, "solution_is_not_long_term_entity": True}


__all__ = [
    "ENTITY_TYPES", "TYPE_COUNTS", "TARGET_STATES", "CONFORMITY_STATES", "IMPACT_STATES", "PERSPECTIVE_STATES",
    "INLINE_IDENTIFIERS", "SCOPED_HOSTS", "RETIRED_TYPES", "catalog_summary", "validate_solution_catalog",
    "resolve_ec_responsibilities", "value_stream_view", "solution_bootstrap_checks", "identity_inheritance",
    "identity_match", "validate_identity_values", "extension_resolve", "business_object_view", "rule_applies",
    "evaluate_rules", "business_event_status", "business_event_handoff", "data_lineage_view",
    "system_traceability_view", "product_supply_view", "nfr_assess", "perspective_coverage", "candidate_to_fact",
    "coverage_assessment", "conformity_assess", "assess_scope", "impact_analysis", "migration_preview",
    "archive_fact", "solution_lifecycle_view",
]
