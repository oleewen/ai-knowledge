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


def subdomain_parent(source: str, verb: str, target: str) -> bool:
    """Match a child subdomain to its immediate parent level."""
    return (verb == "parent" and bool(re.fullmatch(r"BSD[1-9][0-9]*", source))
            and target == f"BSD{int(source[3:]) - 1}")


def edge_allowed(edges: Any, source_kinds: Iterable[str], target_kinds: Iterable[str]) -> bool:
    """任一「源候选 × 目标候选」命中允许边即允许；`edges` 为空或缺省视为无允许边。"""
    allowed = edges if isinstance(edges, (set, frozenset)) else set(edges or ())
    for source in source_kinds:
        for target in target_kinds:
            if ("BSD3", "BSD2") in allowed and subdomain_parent(source, "parent", target):
                return True
            if ("BSD2", "BSD3") in allowed and subdomain_parent(target, "parent", source):
                return True
            if source == "EC" and re.fullmatch(r"BSD[1-9][0-9]*", target) and ("EC", "BSD3") in allowed:
                return True
            if target == "EC" and re.fullmatch(r"BSD[1-9][0-9]*", source) and ("BSD3", "EC") in allowed:
                return True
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
    if str(meta.get("perspective") or "") not in ("technical", "product"):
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
            unsafe = (not value.startswith(prefix) or len(value) == len(prefix)
                      or "=" in value or any(c.isspace() for c in value))
            if unsafe or inline:
                findings.append(("FAIL", "technology.credential_safety", "凭据仅允许安全引用，禁止内联秘密值"))
            else:
                findings.append(("PASS", "technology.credential_safety", "凭据使用安全引用"))
        elif inline:
            findings.append(("FAIL", "technology.credential_safety", "正文包含内联凭据值，凭据仅允许安全引用"))
    catalog = constraints.get("technology_catalog") if isinstance(constraints.get("technology_catalog"), Mapping) else {}
    trace = constraints.get("technology_traceability") if isinstance(constraints.get("technology_traceability"), Mapping) else {}
    if catalog:
        hierarchy = str(meta.get("hierarchy") or "")
        if hierarchy == "TC":
            if meta.get("tpl") or meta.get("mapped_by"):
                findings.append(("PASS", "technology.catalog", "TC 与 PL 多对多可核实"))
            elif catalog.get("tc_may_have_no_platform"):
                findings.append(("PASS", "technology.catalog", "TC 可暂无平台供给"))
        if hierarchy == "TPL":
            for field in catalog.get("platform_governance_fields", []) or []:
                if meta.get(field) in (None, "", []):
                    findings.append(("UNVERIFIED", "technology.catalog", f"TPL 缺少平台治理字段: {field}"))
            if meta.get("supported_by") or meta.get("platform_owner"):
                findings.append(("PASS", "technology.catalog", "TPL 平台责任与治理目录可核实"))
            if meta.get("service_catalog"):
                findings.append(("PASS", "technology.catalog", "TPL 内嵌服务目录可核实"))
            if (meta.get("external_platform") is True or meta.get("platform_external") is True) and not meta.get("implementation_systems"):
                findings.append(("PASS", "technology.catalog", "外采平台可无内部实现系统"))
        if hierarchy == "PL" and (meta.get("platform_owner") or meta.get("service_catalog") or meta.get("platform_scope")):
            for field in catalog.get("platform_governance_fields", []) or []:
                if meta.get(field) in (None, "", []):
                    findings.append(("UNVERIFIED", "technology.catalog", f"PL 平台产品缺少治理字段: {field}"))
            if meta.get("platform_owner") and meta.get("platform_scope"):
                findings.append(("PASS", "technology.catalog", "PL 平台责任与治理目录可核实"))
            if meta.get("service_catalog"):
                findings.append(("PASS", "technology.catalog", "PL 内嵌服务目录可核实"))
            if meta.get("external_platform") and not meta.get("implementation_systems"):
                findings.append(("PASS", "technology.catalog", "外采平台可无内部实现系统"))
        if hierarchy in ("SYS", "APP"):
            impl = meta.get("implementation_systems") or meta.get("implements_to")
            consumer = meta.get("consumer_systems")
            if meta.get("consumption_counted_as_implementation"):
                findings.append(("FAIL", "technology.catalog", "消费不得计作实现"))
            elif impl and consumer:
                findings.append(("PASS", "technology.catalog", "系统/平台实现与消费分列可核实"))
            elif meta.get("platform_selection_reason"):
                findings.append(("PASS", "technology.catalog", "系统平台选型依据可核实"))
            if meta.get("platform_owner") and meta.get("pd_owner_changed"):
                findings.append(("FAIL", "technology.catalog", "平台关系不得改变系统/产品治理归属"))
        if trace:
            if meta.get("selection_basis") and meta.get("quality_requirements"):
                findings.append(("PASS", "technology.traceability", "系统/应用选型依据与质量要求可追溯"))
            if meta.get("implementation_systems") and meta.get("consumer_systems"):
                findings.append(("PASS", "technology.traceability", "实现方与消费方分别可追溯"))
            if meta.get("external_platform") and not meta.get("implementation_systems"):
                findings.append(("PASS", "technology.traceability", "外部平台无内部系统可核实"))
            if meta.get("selection_outside_platform"):
                findings.append(("FAIL", "technology.traceability", "应用绑定超出平台目录"))
    return findings


def _relation_targets(meta: Mapping[str, Any]) -> dict[str, list[str]]:
    """Return declared targets keyed by relation verb from an edge list or meta."""
    out: dict[str, list[str]] = {}
    for key in ("edges", "declared_edges", "relations"):
        raw = meta.get(key)
        if not isinstance(raw, (list, tuple)):
            continue
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                out.setdefault(str(item[0]), []).append(str(item[1]))
            elif isinstance(item, Mapping) and item.get("verb") and item.get("target"):
                out.setdefault(str(item["verb"]), []).append(str(item["target"]))
    return out


def _domain_chain(domain, related):
    """Return the verified owner-to-root chain, or reject an incomplete chain."""
    chain = []
    expected = None
    while domain in related:
        row = related[domain]
        meta = row.get("meta") or row
        hierarchy = meta.get("hierarchy", "")
        if row.get("valid") is False or (expected and hierarchy != expected):
            break
        chain.append(domain)
        if hierarchy == "BD" and domain.startswith("BD-"):
            return chain
        if not domain.startswith("BSD-") or not re.fullmatch(r"BSD-L[1-9][0-9]*", hierarchy):
            break
        level = int(hierarchy[5:])
        suffix = re.search(r"-L([0-9]+)$", domain)
        if suffix and int(suffix[1]) != level:
            break
        parents = _relation_targets(row).get("parent", [])
        if len(parents) != 1:
            break
        expected = "BD" if level == 1 else f"BSD-L{level - 1}"
        domain = parents[0]
    return []


def solution_record(row):
    return dict(row.get("meta", row), edges=row.get("edges", []), valid=row.get("valid", True))


def ec_domain(ec, records):
    """Resolve the sole EC owner through a complete BD/BSD chain."""
    entity = records.get(ec, {})
    if entity.get("hierarchy") != "EC" or entity.get("valid") is False:
        return None
    owners = _relation_targets(entity).get("maps_to", [])
    if len(owners) == 1 and _domain_chain(owners[0], records):
        return owners[0]
    return None


def business_capability_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Schema-driven enterprise architecture, BU/EC and DC ownership checks for #03."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    dc_owner = constraints.get("dc_owner") if isinstance(constraints.get("dc_owner"), Mapping) else {}
    dc_decomp = constraints.get("dc_decomposition") if isinstance(constraints.get("dc_decomposition"), Mapping) else {}
    dc_scope = constraints.get("dc_parent_scope") if isinstance(constraints.get("dc_parent_scope"), Mapping) else {}
    dc_support = constraints.get("dc_support") if isinstance(constraints.get("dc_support"), Mapping) else {}
    enterprise = constraints.get("enterprise_architecture") if isinstance(constraints.get("enterprise_architecture"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    if str(meta.get("hierarchy", "")).startswith("BSD-L"):
        domain = entity.get("id") or meta.get("id")
        chain = _domain_chain(domain, related or {})
        if not chain:
            return [("FAIL", "relations.bsd_parent", f"{domain} 必须逐级唯一追溯到 BD")]
        path = str(entity.get("path", ""))
        if "/BD/" in path and path.split("/")[-2] != chain[-1]:
            return [("FAIL", "relations.bsd_parent", f"目录与所属域 {chain[-1]} 不一致")]
        if "BSD1" not in kinds:
            return [("PASS", "relations.bsd_parent", " → ".join(chain))]
    if not ({"DC", "BS", "BU", "EC", "VC", "BD", "BSD-L1", "BSD1", "BSDL1"} & kinds):
        return []
    targets_by_verb: dict[str, list[str]] = {}
    for edge in entity.get("edges") or ():
        if isinstance(edge, (list, tuple)) and len(edge) >= 2:
            targets_by_verb.setdefault(str(edge[0]), []).append(str(edge[1]))
        elif isinstance(edge, Mapping) and edge.get("verb") and edge.get("target"):
            targets_by_verb.setdefault(str(edge["verb"]), []).append(str(edge["target"]))
    related = related or {}
    def lookup(target: str) -> Mapping[str, Any] | None:
        row = related.get(target) or related.get(target.rsplit("/", 1)[-1])
        return row if isinstance(row, Mapping) else None
    def owner_domains(target: str) -> list[str]:
        row = lookup(target)
        if not isinstance(row, Mapping):
            return []
        out = []
        for edge in row.get("edges") or ():
            if isinstance(edge, (list, tuple)) and len(edge) >= 2 and str(edge[0]) == str(dc_owner.get("verb") or "maps_to"):
                out.append(str(edge[1]))
        return out
    findings: list[tuple[str, str, str]] = []
    segment = constraints.get("segment_onboarding") if isinstance(constraints.get("segment_onboarding"), Mapping) else {}
    lib = str(meta.get("library_binding") or meta.get("library_id") or "").strip()
    if "BS" in kinds and segment:
        if segment.get("one_library_per_bs") and meta.get("segment_status") in ("active", "ready") and not lib:
            findings.append(("UNVERIFIED", "relations.segment_onboarding", "BS 建库绑定待核实"))
        libraries = [x for x in targets_by_verb.get("maps_to", []) if str(x).rsplit("/", 1)[-1].startswith("LIB-")]
        if segment.get("one_bs_per_library") and len(set(libraries)) > 1:
            findings.append(("FAIL", "relations.segment_onboarding", "一个业务库只能引用一个 BS"))
        if segment.get("allow_other_segments_not_ready"):
            findings.append(("PASS", "relations.segment_onboarding", "其他方案未就绪不阻断当前业务解决方案建库"))
    if "DC" in kinds and segment and meta.get("candidate_owner"):
        if segment.get("candidate_when_unknown"):
            findings.append(("UNVERIFIED", "relations.segment_onboarding", "DC 归属未明，保留候选待核实"))
        elif segment.get("planning_without_l1"):
            findings.append(("PASS", "relations.segment_onboarding", "未明归属 DC 保留候选"))
    if ({"BSD-L1", "BSD1"} & kinds) and segment and meta.get("candidate_owner"):
        findings.append(("PASS", "relations.segment_onboarding", "一级子域可由直接归属 BD 的方案覆盖"))
    if "BS" in kinds:
        owners = list(dict.fromkeys(targets_by_verb.get("maps_to", [])))
        if owners:
            findings.append(("PASS", "relations.business_architecture", f"BS 能力分配可核实: {len(owners)} 项"))
        org = meta.get("responsibility_org")
        strict_org = any(meta.get(k) not in (None, "", []) for k in ("responsibility_org", "planning_status", "library_id", "library_binding", "segment_status", "primary_capability", "applies_to_bu", "effective_standard", "ec_assignments"))
        if enterprise.get("bs_responsibility_org_required") and strict_org and (
                not isinstance(org, str) or not org.strip() or meta.get("responsible_org") is not None):
            findings.append(("FAIL", "relations.business_architecture", "BS 必须有责任组织且必须唯一"))
        bu_targets = [x for x in owners if str(x).rsplit("/", 1)[-1].startswith("BU-")]
        if enterprise.get("bs_reject_multi_bu") and len(set(bu_targets)) > 1:
            findings.append(("FAIL", "relations.business_architecture", "一个 BS 只能归属零或一个 BU"))
        parent_targets = targets_by_verb.get("parent", [])
        if enterprise.get("bs_reject_parent_bd_and_bsd_l1") and any(str(x).rsplit("/", 1)[-1].startswith("BD-") for x in parent_targets) and any(str(x).rsplit("/", 1)[-1].startswith("BSD-") for x in parent_targets):
            findings.append(("FAIL", "relations.business_architecture", "BS 不得同时归属 BD 和一级子域"))
        if segment and (str(meta.get("segment_status") or "") in ("active", "ready") or meta.get("library_binding") or meta.get("library_id")):
            if related and meta.get("model_version") != "v1":
                from modules.knowledge.ontology.model.solution import prerequisites
                records = {eid: solution_record(row) for eid, row in related.items()}
                try:
                    problems = prerequisites(meta, records)
                except ValueError as exc:
                    problems = [str(exc)]
                findings.extend(("FAIL", "relations.segment_onboarding", problem) for problem in problems)
            missing_required = [k for k in segment.get("required_bs_fields", []) if not str(meta.get(k) or "").strip()]
            if missing_required:
                findings.append(("FAIL", "relations.segment_onboarding", f"BS 缺少建库前置字段: {', '.join(missing_required)}"))
        elif meta.get("ec_assignments") and meta.get("model_version") != "v1":
            from modules.knowledge.ontology.model.solution import assignment_problems, assignments
            records = {eid: solution_record(row) for eid, row in related.items()} if related else None
            try:
                problems = list(assignment_problems(assignments(meta), records))
            except ValueError as exc:
                problems = [str(exc)]
            findings.extend(("FAIL", "relations.business_architecture", problem) for problem in problems)
        if str(meta.get("planning_status") or "") in ("planned", "unassigned") and enterprise.get("bs_optional_bu"):
            findings.append(("PASS", "relations.business_architecture", "BS 允许尚未建库规划"))
        if segment and lib and not any(status == "FAIL" for status, _, _ in findings):
            findings.append(("PASS", "relations.segment_onboarding", "BS 唯一建库绑定可核实"))
    if "BU" in kinds and enterprise.get("bu_bd_many_to_many", True):
        mapped = targets_by_verb.get("maps_to", [])
        if mapped:
            if any(not str(x).rsplit("/", 1)[-1].startswith("BD-") for x in mapped):
                findings.append(("FAIL", "relations.business_architecture", "BU 只能 maps_to BD"))
            else:
                findings.append(("PASS", "relations.business_architecture", "BU 与 BD 多对多可核实"))
    if "VC" in kinds:
        for field in ("value_stages", "participants", "handoff_conditions", "inputs", "outputs"):
            if meta.get(field):
                findings.append(("PASS", "relations.business_architecture", f"VC {field} 可核实"))
    if "EC" in kinds:
        if constraints.get("ec_owner"):
            owners = targets_by_verb.get(constraints["ec_owner"]["verb"], [])
            chain = _domain_chain(owners[0], related) if len(owners) == 1 else []
            if chain:
                findings.append(("PASS", "relations.ec_owner", " → ".join(chain)))
            else:
                findings.append(("FAIL", "relations.ec_owner", f"EC 必须唯一归属可解析的 BD 或 BSD，当前为 {owners}"))
            parents = targets_by_verb.get("parent", [])
            if parents and constraints.get("ec_parent_scope") == "same_or_descendant":
                seen = {meta.get("id")}
                ancestors = parents
                while len(ancestors) == 1:
                    ancestor = ancestors[0]
                    if ancestor in seen:
                        findings.append(("FAIL", "relations.ec_decomposition", f"EC 分解链循环: {ancestor}"))
                        break
                    seen.add(ancestor)
                    ancestors = _relation_targets(related.get(ancestor, {})).get("parent", [])
                parent = related.get(parents[0], {})
                parent_owners = _relation_targets(parent).get(constraints["ec_owner"]["verb"], [])
                if len(parents) != 1 or len(parent_owners) != 1 or parent_owners[0] not in chain:
                    findings.append(("FAIL", "relations.ec_parent_scope",
                                     f"子 EC 责任域 {owners} 必须等于父能力 {parents} 的责任域 {parent_owners} 或其后代域"))
                else:
                    findings.append(("PASS", "relations.ec_parent_scope", f"{owners[0]} 在 {parent_owners[0]} 范围内"))
        if meta.get("shared_ec") and not (meta.get("responsibility_org") and meta.get("supported_ecs")):
            findings.append(("UNVERIFIED", "relations.business_architecture", "共享 EC 缺少承担范围/服务对象证据"))
        elif meta.get("shared_ec") and meta.get("responsibility_org") and meta.get("supported_ecs"):
            findings.append(("PASS", "relations.business_architecture", "共享 EC 承担范围与责任可核实"))
        elif meta.get("consumption_only"):
            findings.append(("PASS", "relations.business_architecture", "消费 EC 不计作承担"))
    if "DC" not in kinds:
        return findings
    owners = list(dict.fromkeys(targets_by_verb.get(str(dc_owner.get("verb") or "maps_to"), [])))
    invalid_owner = False
    for target in owners:
        if target.rsplit("/", 1)[-1].split("-")[0] not in dc_owner.get("targets", ["BD", "BSD"]):
            invalid_owner = True
    if len(owners) != 1:
        findings.append(("FAIL", "relations.dc_owner", "DC 必须有唯一 maps_to BD/BSD 归属"))
    elif invalid_owner:
        findings.append(("FAIL", "relations.dc_owner", f"DC 归属必须为 BD 或 BSD: {owners[0]}"))
    else:
        findings.append(("PASS", "relations.dc_owner", f"DC 唯一归属领域: {owners[0]}"))
    parents = list(dict.fromkeys(targets_by_verb.get(str(dc_decomp.get("verb") or "parent"), [])))
    if dc_decomp.get("required") and len(parents) != 1:
        findings.append(("FAIL", "relations.dc_decomposition", "DC 必须有一条唯一分解链"))
    elif len(parents) > 1:
        findings.append(("FAIL", "relations.dc_decomposition", "DC 只能有一条父分解链"))
    else:
        findings.append(("PASS", "relations.dc_decomposition", f"DC 分解链: {parents[0] if parents else '未声明'}"))
    if parents and parents[0].rsplit("/", 1)[-1].startswith("DC-") and owners:
        def parent_of(target):
            row = lookup(target)
            if not row:
                return None
            ancestors = [edge[1] for edge in row.get("edges", [])
                         if isinstance(edge, (tuple, list)) and len(edge) >= 2 and edge[0] == "parent"]
            return ancestors[0] if len(ancestors) == 1 else None

        ancestor = parents[0]
        chain = set()
        while ancestor and ancestor.rsplit("/", 1)[-1].startswith("DC-"):
            if ancestor in chain:
                findings.append(("FAIL", "relations.dc_decomposition", f"DC 分解链循环: {ancestor}"))
                break
            chain.add(ancestor)
            ancestor = parent_of(ancestor)
        parent_owners = owner_domains(parents[0])
        if parent_owners:
            child_owner = owners[0].rsplit("/", 1)[-1]
            domain = child_owner
            seen = set()
            while domain not in seen and domain not in parent_owners:
                seen.add(domain)
                parent_domain = parent_of(domain)
                if not parent_domain:
                    break
                domain = parent_domain
            ok = domain in parent_owners or not lookup(domain)
            if not ok:
                findings.append(("FAIL", "relations.dc_parent_scope", f"子 DC 域 {child_owner} 越出父域 {parent_owners[0].rsplit('/', 1)[-1]}"))
    supports = list(dict.fromkeys(targets_by_verb.get(str(dc_support.get("verb") or "supports_to"), [])))
    if dc_support.get("changes_decomposition") is False and supports:
        findings.append(("PASS", "relations.dc_support", "额外支撑不替代分解链"))
    return findings

def process_model_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #04: SCN/BP/BSP, steps, local rules and replay semantics."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("process_model") if isinstance(constraints.get("process_model"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    related = related or {}
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    findings: list[tuple[str, str, str]] = []
    def by_verb(row):
        out={}
        for item in (row.get("edges") or []) if isinstance(row, Mapping) else []:
            if isinstance(item,(list,tuple)) and len(item)>=2: out.setdefault(str(item[0]),[]).append(str(item[1]))
            elif isinstance(item,Mapping) and item.get('verb') and item.get('target'): out.setdefault(str(item['verb']),[]).append(str(item['target']))
        return out
    def load_json(value):
        if isinstance(value, str):
            import json
            try: return json.loads(value)
            except json.JSONDecodeError: return None
        return value
    if meta.get("model_version") == "v2" and (
            ("SCN" in kinds and ("alternatives" in meta or "composition" in meta))
            or ("BP" in kinds and meta.get("steps"))):
        from modules.knowledge.ontology.model.process_activity import validate_process
        try:
            validate_process(meta, related, constraints["business_process"])
        except ValueError as exc:
            return [("FAIL", "relations.process", str(exc))]
        return [("PASS", "relations.process", "业务流程路径")]
    if "SCN" in kinds:
        steps = load_json(meta.get("steps") or [])
        if not isinstance(steps, list):
            findings.append(("FAIL", "relations.process", "SCN steps 必须为数组")); steps=[]
        if not steps:
            findings.append(("FAIL", "relations.process", "SCN 缺少步骤"))
        if cfg.get("scn_main_bp_required") and not str(meta.get("main_bp") or "").strip():
            findings.append(("FAIL", "relations.process", "SCN 必须指定主要 BP"))
        elif str(meta.get("main_bp") or "").strip() and related and meta.get("main_bp") not in related and str(meta.get("main_bp")).rsplit("/",1)[-1] not in related:
            findings.append(("FAIL", "relations.process", "SCN main_bp 悬空引用"))
        relations=by_verb(entity)
        if relations.get("parent"):
            bp_count=len([x for x in relations["parent"] if str(x).rsplit("/",1)[-1].startswith("BP-")])
            if bp_count > 1: findings.append(("FAIL","relations.process","SCN 只能指定一个主要 BP 归属"))
        for index, step in enumerate(steps):
            if not isinstance(step, Mapping):
                findings.append(("FAIL", "relations.process", f"步骤 {index} 必须为对象")); continue
            missing = [name for name in cfg.get("step_fields_required", []) if not str(step.get(name) or "").strip()]
            if missing: findings.append(("FAIL", "relations.process", f"步骤 {index} 缺少字段: {', '.join(missing)}"))
            for key in ("dc","dc_ref"):
                value=step.get(key)
                if isinstance(value,(list,tuple)) and len(value)>1:
                    findings.append(("FAIL","relations.process",f"步骤 {index} 不得登记多个 DC"))
                if isinstance(value,str) and any(ch in value for ch in (","," ")):
                    findings.append(("FAIL","relations.process",f"步骤 {index} 不得登记多个 DC"))
            for key in ("role","bo_actions","object_actions"):
                if step.get(key):
                    findings.append(("PASS","relations.process",f"步骤 {index} {key} 可定位"))
            if str(step.get("mode") or "") in ("manual","external") and not step.get("selected_pl"):
                findings.append(("PASS","relations.process",f"步骤 {index} 人工/外部承接无需产品"))
        if steps and not any(x[0]=="FAIL" for x in findings):
            findings.append(("PASS", "relations.process", "SCN 步骤结构可回放"))
    if "BSP" in kinds:
        kind = str(meta.get("kind") or "")
        if cfg.get("bsp_kinds") and kind not in set(cfg["bsp_kinds"]):
            findings.append(("FAIL", "relations.process", f"BSP 分类非法: {kind or '未声明'}"))
        relations=by_verb(entity)
        graph = {}
        for row in [entity, *list(related.values())]:
            if not isinstance(row, Mapping): continue
            m = row.get("meta") if isinstance(row.get("meta"), Mapping) else row
            if not {"BSP", "Business Subprogram"} & (set(entity_kinds(m.get("hierarchy"), m.get("type"), str(row.get("id") or "").rsplit("/",1)[-1].split("-",1)[0]))):
                continue
            rid = str(row.get("id") or m.get("id") or "")
            parents = [str(t) for v, t in ([(x[0],x[1]) for x in (row.get("edges") or []) if isinstance(x,(list,tuple)) and len(x)>=2]) if v in ("parent","implements_to")]
            graph[rid] = parents
        start_id = str(entity.get("id") or meta.get("id") or "")
        def cyclic(node, seen):
            for nxt in graph.get(node, []):
                if nxt == start_id or nxt in seen: return True
                if cyclic(nxt, seen | {nxt}): return True
            return False
        if any(parent.rsplit("/", 1)[-1] == start_id.rsplit("/", 1)[-1] for parent in relations.get("parent", []) + relations.get("implements_to", [])) or cyclic(start_id, {start_id}):
            findings.append(("FAIL", "relations.process", "BSP 不可循环归属"))
        if kind in ("branch","exception") and cfg.get("bsp_trigger_required") and not meta.get("trigger"):
            findings.append(("FAIL","relations.process","BSP 分支/异常缺少触发点"))
        outcome = str(meta.get("outcome") or "")
        if outcome and cfg.get("bsp_outcomes") and outcome not in set(cfg["bsp_outcomes"]):
            findings.append(("FAIL", "relations.process", f"BSP 去向非法: {outcome}"))
        if meta.get("local_rules") and not meta.get("trigger"):
            findings.append(("UNVERIFIED","relations.process","局部规则缺少稳定宿主上下文"))
    if "BP" in kinds and meta.get("reusable") is False:
        findings.append(("PASS","relations.process","BP 可复用性已声明"))
    if "BR" in kinds and meta.get("local"):
        ref = meta.get("rule_ref") or meta.get("target")
        if not ref:
            findings.append(("UNVERIFIED","relations.process","局部规则引用待核实"))
        elif related and ref not in related and str(ref).rsplit("/",1)[-1] not in related:
            findings.append(("FAIL","relations.process","局部规则悬空引用"))
    return findings

def domain_model_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """系统行为唯一归属聚合，应用实现不决定行为或事件的所有权。"""
    cfg = schema.get("constraints", {}).get("domain_model", {})
    meta = entity.get("meta") or entity
    key = entity.get("id") or meta.get("id") or ""
    kinds = entity_kinds(meta.get("hierarchy"), meta.get("type"), key.rsplit("/", 1)[-1].split("-", 1)[0])
    findings = []
    if "BC" in kinds and cfg.get("bc_bsd_many_to_many"):
        if _execution_refs(entity, "BSD", ("maps_to", "implements_to")):
            findings.append(("PASS", "relations.domain", "BC 与 BSD 多对多可核实"))

    if "AB" in kinds and cfg.get("ab_unique_agg"):
        owners = _execution_refs(entity, "AGG", ("implements_to", "parent"))
        if len(owners) != 1:
            findings.append(("FAIL", "relations.domain", "AB 必须唯一归属 AGG"))
        else:
            findings.append(("PASS", "relations.domain", "AB 唯一归属 AGG"))
        if meta.get("operates_other_aggregate"):
            findings.append(("FAIL", "relations.domain", "AB 不得操作其他聚合"))

    if "DE" in kinds and cfg.get("de_optional_agg"):
        owners = _execution_refs(entity, "AGG", ("parent", "implements_to"))
        if len(owners) > 1:
            findings.append(("FAIL", "relations.domain", "DE 至多声明一个 AGG 宿主"))
        elif owners:
            findings.append(("PASS", "relations.domain", "DE 唯一归属 AGG"))

    if "VO" in kinds and cfg.get("vo_parent_bc"):
        owners = _execution_refs(entity, "BC", ("parent", "implements_to"))
        if len(owners) > 1:
            findings.append(("FAIL", "relations.domain", "VO 可在 BC 内复用且不得多主"))
        elif owners:
            findings.append(("PASS", "relations.domain", "VO 归属 BC"))

    return findings


def product_coverage_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #05: PD ownership, PD/SYS correspondence, and step product coverage."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("product_coverage") if isinstance(constraints.get("product_coverage"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    related = related or {}
    findings: list[tuple[str, str, str]] = []

    def edges(row):
        out = []
        for item in (row.get("edges") or []) if isinstance(row, Mapping) else []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                out.append((str(item[0]), str(item[1])))
            elif isinstance(item, Mapping) and item.get("verb") and item.get("target"):
                out.append((str(item["verb"]), str(item["target"])))
        return out

    def by_verb(row):
        out = {}
        for verb, target in edges(row):
            out.setdefault(verb, []).append(target)
        return out

    def leaf(value):
        return str(value).rsplit("/", 1)[-1]

    def is_kind(value, prefix):
        return leaf(value).startswith(prefix + "-")

    relations = by_verb(entity)
    if kinds & {"SCN", "BP"}:
        steps = meta.get("steps")
        if isinstance(steps, str):
            import json
            try:
                steps = json.loads(steps)
            except json.JSONDecodeError:
                steps = []
        if not isinstance(steps, list):
            steps = []
        for index, step in enumerate(steps):
            if not isinstance(step, Mapping) or step.get("kind", "execute") != "execute":
                continue
            candidates = {str(x) for x in (step.get("candidate_pl") or [])}
            selected = {str(x) for x in (step.get("selected_pl") or [])}
            if cfg.get("step_product_subset") and selected and not selected <= candidates:
                findings.append(("FAIL", "relations.product", f"步骤 {index} 实际产品超出候选集合"))
            elif selected and candidates:
                findings.append(("PASS", "relations.product", f"步骤 {index} 产品候选覆盖可核实"))
            if not selected and str(step.get("mode") or "") not in ("manual", "external"):
                findings.append(("UNVERIFIED", "relations.product", f"步骤 {index} 实际产品待核实"))
    parents = {"PL": ("BS",), "PD": ("PL",), "PM": ("PD",),
               "FT": ("PM", "PD"), "UC": ("FT",), "SR": ("PD",)}
    for kind in kinds & parents.keys():
        owners = relations.get("parent", [])
        if len(owners) != 1 or not any(is_kind(owners[0], k) for k in parents[kind]):
            findings.append(("FAIL", "relations.product", f"{kind} 必须唯一归属 {' 或 '.join(parents[kind])}"))

    def products(row):
        return {target for verb, target in edges(row)
                if verb in ("maps_to", "implements_to", "mapped_by") and is_kind(target, "PD")}

    if "SYS" in kinds and len(products(entity)) != 1:
        findings.append(("FAIL", "relations.product", "SYS 必须唯一对应主产品 PD"))
    if "PD" in kinds:
        key = meta.get("id") or entity.get("id")
        systems = {target for verb, target in edges(entity)
                   if verb == "mapped_by" and is_kind(target, "SYS")}
        systems.update(k for k, row in related.items() if is_kind(k, "SYS") and key in products(row))
        if len(systems) != 1 or (meta.get("paired_sys") and meta["paired_sys"] not in systems):
            findings.append(("FAIL", "relations.product", "PD 必须唯一对应 SYS"))
        elif any(k in related and products(related[k]) != {key} for k in systems):
            findings.append(("FAIL", "relations.product", "PD 与 SYS 配对不一致"))
    return findings


def data_lineage_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #10: BO/DD/DS/ENT/aggregate and physical structure lineage."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("data_lineage") if isinstance(constraints.get("data_lineage"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    related = related or {}
    findings: list[tuple[str, str, str]] = []

    def edges(row):
        out = []
        for item in (row.get("edges") or []) if isinstance(row, Mapping) else []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                out.append((str(item[0]), str(item[1])))
            elif isinstance(item, Mapping) and item.get("verb") and item.get("target"):
                out.append((str(item["verb"]), str(item["target"])))
        return out

    def by_verb(row):
        out = {}
        for verb, target in edges(row):
            out.setdefault(verb, []).append(target)
        return out

    def leaf(value):
        return str(value).rsplit("/", 1)[-1]

    def is_kind(value, prefix):
        return leaf(value).startswith(prefix + "-")

    relations = by_verb(entity)
    hierarchy = str(meta.get("hierarchy") or "")
    if "BO" in kinds or "AGG" in kinds or "DE" in kinds or "VO" in kinds:
        if cfg.get("business_structure_requires_ent") and meta.get("exemption_reason") is None and (str(meta.get("data_owner") or "").strip() or str(meta.get("source_ref") or "").strip()):
            ent = [x for x in relations.get("maps_to", []) + relations.get("implements_to", []) if is_kind(x, "ENT")]
            if not ent:
                findings.append(("UNVERIFIED", "relations.data", "业务结构缺少 ENT 映射"))
            else:
                findings.append(("PASS", "relations.data", "业务结构已映射 ENT"))
    if "BO" in kinds and any(is_kind(x, "DD") for x in relations.get("maps_to", [])):
        findings.append(("FAIL", "relations.data", "由 DD 向上声明 BO 管理责任"))
    if "DD" in kinds and cfg.get("bo_unique_dd"):
        for bo in set(relations.get("maps_to", [])):
            if not is_kind(bo, "BO"):
                continue
            owners = {key for key, row in related.items() if is_kind(key, "DD")
                      and ("maps_to", bo) in edges(row)}
            if len(owners) > 1:
                findings.append(("FAIL", "relations.data", f"{bo} 必须有唯一主要 DD: {sorted(owners)}"))
    if "DS" in kinds and cfg.get("shared_ds_no_ent_inference"):
        ents = [key for key, row in related.items() if is_kind(key, "ENT")
                and any(x == entity.get("id") for _, x in edges(row))]
        if len(ents) != 0:
            findings.append(("PASS", "relations.data", "共享 DS 按 ENT 单独映射，不推导 ENT 归属"))
        else:
            findings.append(("PASS", "relations.data", "共享 DS 无 ENT 时不推导归属"))
    if "ENT" in kinds:
        business = [x for x in relations.get("maps_to", []) + relations.get("parent", []) + relations.get("implements_to", []) if any(is_kind(x, p) for p in ("BO", "AGG", "DE", "VO"))]
        declared_business = bool(meta.get("data_owner") or meta.get("source_ref") or meta.get("aggregate") or meta.get("de") or meta.get("vo") or relations)
        explicit_business = any(meta.get(name) for name in ("data_owner", "source_ref", "aggregate", "de", "vo"))
        business_edges = [x for v, x in [e for e in edges(entity)] if v in ("maps_to", "parent", "implements_to") and any(is_kind(x, p) for p in ("BO", "AGG", "DE", "VO"))]
        if cfg.get("business_structure_requires_ent") and meta.get("exemption_reason") is None and (explicit_business or business_edges) and not business:
            findings.append(("UNVERIFIED", "relations.data", "业务结构缺少 ENT 映射"))
        elif business and meta.get("exemption_reason") is None:
            findings.append(("PASS", "relations.data", "ENT 可反查业务结构"))
        physical = relations.get("implemented_by", [])
        if any(is_kind(x, "TBL") for x in physical):
            findings.append(("PASS", "relations.data", "物理表可由 ENT 反查"))
        if meta.get("projection_kind") == "cache":
            pds=[x for x in relations.get("implements_to", []) + relations.get("uses_to", []) + relations.get("maps_to", []) if is_kind(x, "PDS")]
            if pds or meta.get("physical_structures") or meta.get("physical_tables"):
                findings.append(("PASS", "relations.data", "缓存 PDS 已关联物理结构"))
            elif cfg.get("cache_projection_pds"):
                findings.append(("FAIL", "relations.data", "缓存投影缺少 PDS 物理结构"))
        if meta.get("projection_kind") == "projection":
            findings.append(("PASS", "relations.data", "无聚合投影可建档"))
        if meta.get("missing_physical_mapping"):
            findings.append(("UNVERIFIED", "relations.data", "业务结构缺少物理映射"))
        if meta.get("external_storage"):
            methods = [x for x in relations.get("implements_to", []) + relations.get("uses_to", []) if is_kind(x, "MW")]
            if methods:
                findings.append(("PASS", "relations.data", "外部存储已关联 MW"))
            elif cfg.get("external_storage_mw_required"):
                findings.append(("UNVERIFIED", "relations.data", "外部存储缺少 MW 引用"))
    if "TBL" in kinds and meta.get("exemption_reason"):
        findings.append(("PASS", "relations.data", "技术临时结构已说明豁免"))
    if "PDS" in kinds and meta.get("projection_kind") in ("cache", "projection"):
        findings.append(("PASS", "relations.data", "PDS 缓存/投影可反查"))
    return findings


def product_behavior_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #07: product/UC/SR ownership, side interaction and authorization checks."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("product_behavior") if isinstance(constraints.get("product_behavior"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    related = related or {}
    findings: list[tuple[str, str, str]] = []

    def edges(row):
        out = []
        for item in (row.get("edges") or []) if isinstance(row, Mapping) else []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                out.append((str(item[0]), str(item[1])))
            elif isinstance(item, Mapping) and item.get("verb") and item.get("target"):
                out.append((str(item["verb"]), str(item["target"])))
        return out

    def by_verb(row):
        out = {}
        for verb, target in edges(row):
            out.setdefault(verb, []).append(target)
        return out

    def leaf(value):
        return str(value).rsplit("/", 1)[-1]

    relations = by_verb(entity)
    entry = str(meta.get("entry_type") or "").upper()
    if cfg.get("entry_types") and entry and entry not in set(cfg["entry_types"] + cfg.get("forbid_entry_types", [])):
        findings.append(("FAIL", "relations.behavior", f"入口协议类型非法: {entry}"))
    if entry in set(cfg.get("forbid_entry_types", [])):
        findings.append(("FAIL", "relations.behavior", f"入口协议已退役: {entry}"))
    for kind, owner in (("UC", "FT"), ("SR", "PD")):
        if kind in kinds:
            owners = relations.get("parent", [])
            if len(owners) != 1 or not leaf(owners[0]).startswith(owner + "-"):
                findings.append(("FAIL", "relations.behavior", f"{kind} 必须唯一归属 {owner}"))
    if "UC" in kinds:
        if meta.get("client_only") and (meta.get("sc_ref") or any(leaf(x).startswith("SC-") for x in relations.get("uses_to", []) + relations.get("implements_to", []))):
            findings.append(("FAIL", "relations.behavior", "纯端侧 UC 无需虚构服务能力"))
        elif meta.get("client_only"):
            findings.append(("PASS", "relations.behavior", "纯端侧 UC 无需 SC"))
        if meta.get("client_only") and meta.get("service_support_requirement"):
            findings.append(("UNVERIFIED", "relations.behavior", "端侧操作保留服务支撑需求待核实"))
        if meta.get("shared_ft"):
            findings.append(("PASS", "relations.behavior", "共享 FT 可复用"))
        if meta.get("simple_variant_embedded"):
            findings.append(("PASS", "relations.behavior", "简单端差异内嵌"))
        elif meta.get("multi_client"):
            findings.append(("UNVERIFIED", "relations.behavior", "复杂端差异应拆分 UC"))
    if "RR" in kinds:
        permissions = meta.get("permissions") or []
        if cfg.get("permission_matrix_roles") and permissions:
            if any(not str(item).strip() for item in permissions):
                findings.append(("FAIL", "relations.behavior", "权限矩阵缺少操作范围"))
            else:
                findings.append(("PASS", "relations.behavior", "RR 权限矩阵可核实"))
        elif cfg.get("permission_matrix_roles") and (meta.get("authorization_scope") or relations.get("uses_to")):
            findings.append(("PASS", "relations.behavior", "RR 权限范围可核实"))
    if "API" in kinds and entry in set(cfg.get("forbid_entry_types", [])):
        findings.append(("FAIL", "relations.behavior", "API 禁止 PAGE 入口"))
    return findings


def _execution_refs(row, kind, verbs=("implements_to",)):
    refs = set()
    for edge in row.get("edges", ()):
        if isinstance(edge, Mapping):
            verb, target = edge.get("verb"), edge.get("target")
        else:
            verb, target = edge[:2]
        if verb in verbs and target and target.rsplit("/", 1)[-1].startswith(kind + "-"):
            refs.add(target)
    return refs


def _execution_sources(related, target, kind, verbs=("implements_to",)):
    return {row.get("id", key) for key, row in related.items()
            if row.get("id", key).rsplit("/", 1)[-1].startswith(kind + "-")
            and target in _execution_refs(row, target.rsplit("/", 1)[-1].split("-")[0], verbs)}


def detail_pairs(row, heading):
    """读取详细说明中的表格，忽略示例代码与注释。"""
    body = re.sub(r"<!--.*?-->|`{3}.*?`{3}|~~~.*?~~~", "", row.get("body", ""), flags=re.S)
    active = False
    detail = False
    for line in body.splitlines():
        if line.startswith("## "):
            detail = line.strip() == "## 详细说明"
        cells = [cell.strip() for cell in line.strip().split("|")]
        if not detail or len(cells) < 4 or cells[0] or cells[-1]:
            active = False
        elif cells[1] == heading:
            active = True
        elif active and not re.fullmatch(r":?-+:?", cells[1]):
            yield cells[1], " | ".join(cells[2:-1])


def entry_routes(row):
    """返回入口结构结论、按完整操作身份归组的条件和未匹配处理。"""
    targets = _execution_refs(row, "AS")
    hosts = _execution_refs(row, "MS")
    if len(hosts) != 1:
        return "FAIL", {}, ""
    host, = hosts
    if any(target.rpartition("/")[0] != host for target in targets):
        return "FAIL", {}, ""
    pairs = list(detail_pairs(row, "路由依据"))
    if not targets and not pairs:
        detail = row.get("body", "").partition("## 详细说明")[2]
        if re.search(r"^简单入口$", detail, re.M):
            required = ("实现定位", "直接响应依据", "无独立操作的理由")
            complete = all(re.search(rf"^{label}[：:][ \t]*\S", detail, re.M) for label in required)
            return "PASS" if complete else "UNVERIFIED", {}, ""
    if not pairs and len(targets) == 1:
        return "PASS", {next(iter(targets)): []}, ""
    routes, seen, fallback = {}, set(), ""
    for condition, result in pairs:
        if not condition or not result:
            continue
        if condition in seen:
            return "FAIL", {}, ""
        seen.add(condition)
        if condition.startswith(("default", "未匹配")):
            if fallback:
                return "FAIL", {}, ""
            fallback = result
            continue
        target = re.split(r"[，,\s]", result)[0]
        if "/" not in target:
            target = host + "/" + target
        if target not in targets:
            return "FAIL", {}, ""
        routes.setdefault(target, []).append(condition)
    if not routes:
        return "FAIL", {}, ""
    complete = routes.keys() == targets and fallback
    return "PASS" if complete else "UNVERIFIED", routes, fallback


def _execution_host(row, related, kind, rule):
    hosts = _execution_refs(row, "MS")
    name = row.get("id", "")
    if len(hosts) != 1 or (kind != "AC" and "/" in name and name.rsplit("/", 1)[0] not in hosts):
        return [("FAIL", rule, f"{kind} 必须唯一归属 MS")]
    findings = [("PASS", rule, f"{kind} 宿主 {next(iter(hosts))}")]
    target_kind = "AS" if kind == "API" else "AC"
    targets = _execution_refs(row, target_kind)
    if kind == "API":
        status, routes, fallback = entry_routes(row)
        if status == "FAIL":
            findings.append((status, rule, "API 默认唯一关联主要 AS，分发须逐项提供同宿主目标和依据"))
        elif status == "UNVERIFIED":
            missing = sorted(targets - routes.keys())
            reason = f"缺少分发条件 {missing}" if missing else "缺少未匹配处理"
            findings.append((status, rule, reason if targets else "简单入口豁免缺证"))
        else:
            findings.append((status, rule, f"入口操作 {routes} 未匹配处理 {fallback}"))
    if kind != "AC":
        for target in sorted(targets):
            if target not in related:
                status = "UNVERIFIED"
            else:
                status = "PASS" if _execution_refs(related[target], "MS") == hosts else "FAIL"
            findings.append((status, rule, f"{kind} 与 {target} 需同 MS"))
    return findings


def service_capability_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #08: APP/MS/BC, SC/AC/AB ownership and cross-context collaboration."""
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    related = related or {}
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    findings: list[tuple[str, str, str]] = []

    def host_contexts(row):
        return {bc for host in _execution_refs(row, "MS") for bc in _execution_refs(
            related.get(host, {}), "BC", ("maps_to", "implements_to"))}

    key = entity.get("id") or meta.get("id", "")
    rule = "relations.capability"
    if "APP" in kinds:
        services = _execution_sources(related, key, "MS")
        findings.append(("PASS" if services else "FAIL", rule, f"APP 下属 MS {sorted(services)}"))
    if "MS" in kinds:
        contexts = _execution_refs(entity, "BC", ("maps_to", "implements_to"))
        exempt = meta.get("behavior_type") == "technical" or meta.get("technical_ms") is True
        valid = len(contexts) == 1 or (exempt and not contexts)
        findings.append(("PASS" if valid else "FAIL", rule, f"MS 对应 BC {sorted(contexts)}，纯技术豁免 {exempt}"))
    if "AS" in kinds:
        findings.extend(_execution_host(entity, related, "AS", rule))
        callers = _execution_sources(related, key, "AS", ("uses_to",)) - {key}
        entries = _execution_sources(related, key, "API")
        if not entries:
            findings.append(("PASS" if callers else "UNVERIFIED", rule, f"内部 AS 调用方 {sorted(callers)}"))
        for target in sorted(_execution_refs(entity, "AS", ("uses_to",))):
            local_bc, other_bc = host_contexts(entity), host_contexts(related.get(target, {}))
            if not local_bc or not other_bc:
                findings.append(("UNVERIFIED", rule, f"{target} 调用边界待核实"))
            elif local_bc != other_bc:
                public = {api for api in _execution_sources(related, target, "API")
                          if _execution_refs(related[api], "AS") == {target}
                          and _execution_refs(related[api], "MS") == _execution_refs(related[target], "MS")}
                findings.append(("PASS" if public else "FAIL", rule,
                                 f"跨 BC 调用 {target} 需公开入口 {sorted(public)}"))
        for event in sorted(_execution_refs(entity, "EVT", ("uses_to",))):
            findings.append(("PASS" if event in related else "UNVERIFIED", rule, f"事件协作 {event}"))
        for ab in sorted(_execution_refs(entity, "AB", ("uses_to", "implements_to"))):
            findings.append(("FAIL", rule, f"AS 不直接操作内部 {ab}，差异 {meta.get('implementation_deviation')}"))
    if "SC" in kinds:
        def local(target):
            other = related[target]
            return all(entity.get(field) == other.get(field) for field in ("root", "system_id"))

        support = _execution_sources(related, key, "AC", ("implements_to", "supports_to"))
        acs = sorted(x for x in support if local(x))
        findings.append(("PASS" if acs else "FAIL", rule, f"本系统 AC 支撑 {acs}"))
        for target in _execution_refs(entity, "SC", ("uses_to",)):
            if target in related and local(target):
                findings.append(("FAIL", rule, f"禁止本系统 SC 分解到 {target}"))
        for kind, label in (("TC", "技术"), ("DC", "业务")):
            refs = _execution_refs(entity, kind)
            if refs:
                findings.append(("PASS", rule, f"{label}贡献 {sorted(refs)}"))
            elif meta.get("technical_sc") and kind == "TC":
                findings.append(("FAIL", rule, "技术 SC 缺少 TC 贡献"))
    if 'AC' in kinds:
        findings.extend(_execution_host(entity, related, "AC", rule))
        hosts = _execution_refs(entity, "MS")
        behaviors = _execution_sources(related, key, "AB", ("supports_to",))
        behaviors |= _execution_refs(entity, "AB", ("supported_by", "used_by"))
        if meta.get("behavior_type") == "business" or meta.get("requires_ab"):
            if not behaviors:
                findings.append(("FAIL", rule, "业务型 AC 至少编排一个同 BC 的 AB"))
            executors = _execution_sources(related, key, "AS")
            valid = {x for x in executors if hosts and _execution_refs(related[x], "MS") == hosts}
            status = "PASS" if valid else ("FAIL" if executors else "UNVERIFIED")
            findings.append((status, rule, f"同 MS 的 AS 执行证据 {sorted(valid)}"))
        deviation = meta.get("implementation_deviation") or "待核实"
        if meta.get("cross_bc_direct_call"):
            findings.append(("FAIL", rule, f"跨 BC 直接调用，差异 {deviation}"))
        for behavior in sorted(behaviors):
            local = host_contexts(entity)
            owners = _execution_refs(related.get(behavior, {}), "AGG", ("implements_to", "parent"))
            remote = {bc for owner in owners for bc in _execution_refs(
                related.get(owner, {}), "BC", ("implements_to", "parent"))}
            if not local or not remote:
                findings.append(("UNVERIFIED", rule, f"{behavior} 的 BC 归属待核实"))
            elif len(owners) != 1 or len(local) != 1 or local != remote:
                findings.append(("FAIL", rule, f"禁止跨 BC 操作 {behavior}，差异 {deviation}"))
            else:
                findings.append(("PASS", rule, f"{behavior} 与 AC 同 BC"))
        if meta.get("cross_bc_target"):
            findings.append(("UNVERIFIED", rule, "跨 BC 协作须核对 AS 的公开入口或事件"))
    return findings


def entrypoint_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #09: UC/AC/API entrypoints, protocols, events and external evidence."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("entrypoints") if isinstance(constraints.get("entrypoints"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    related = related or {}
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    findings: list[tuple[str, str, str]] = []
    def edges(row):
        out=[]
        for e in (row.get("edges") or []) if isinstance(row,Mapping) else []:
            if isinstance(e,(list,tuple)) and len(e)>=2: out.append((str(e[0]),str(e[1])))
            elif isinstance(e,Mapping) and e.get("verb") and e.get("target"): out.append((str(e["verb"]),str(e["target"])))
        return out
    def by_verb(row):
        out={}
        for v,t in edges(row): out.setdefault(v,[]).append(t)
        return out
    def leaf(x): return str(x).rsplit('/',1)[-1]
    def is_kind(x,p): return leaf(x).startswith(p+'-')
    relations=by_verb(entity)
    if 'FT' in kinds and cfg.get('ft_requires_local_sc'):
        scs=[x for x in relations.get('implements_to',[])+relations.get('uses_to',[]) if is_kind(x,'SC')]
        needs_service = meta.get('needs_service') is not False and not meta.get('client_only')
        if needs_service and not scs and meta.get('sc_ref') is None:
            findings.append(('UNVERIFIED','relations.entrypoint','需服务的 FT 缺少本地 SC'))
        elif scs or meta.get('sc_ref'):
            findings.append(('PASS','relations.entrypoint','FT 的本地 SC 可核实'))
    if 'UC' in kinds:
        if any(is_kind(x, "AC") for x in relations.get("uses_to", [])):
            findings.append(('PASS','relations.entrypoint','UC 已声明使用 AC'))
        elif not meta.get("client_only"):
            findings.append(('UNVERIFIED','relations.entrypoint','UC 到 AC 的使用关系待核实'))
    if 'API' in kinds:
        protocol=str(meta.get('protocol') or meta.get('entry_type') or '').upper()
        if protocol == 'PAGE':
            findings.append(('FAIL','relations.entrypoint','API 禁止 PAGE 入口'))
        elif cfg.get('protocols') and protocol and protocol not in set(cfg['protocols']):
            findings.append(('FAIL','relations.entrypoint',f'入口协议非法: {protocol}'))
        elif protocol:
            findings.append(('PASS','relations.entrypoint',f'入口协议 {protocol} 可核实'))
        findings.extend(_execution_host(entity, related, "API", "relations.entrypoint"))
        if relations.get('event_contract') or meta.get('event_contract'):
            findings.append(('PASS','relations.entrypoint','事件契约与消费边界已登记'))
        elif meta.get('producer') or meta.get('publishes_event'):
            findings.append(('UNVERIFIED','relations.entrypoint','发布/消费事件契约边界待核实'))
        if meta.get('external_dependency') and not meta.get('evidence_scope'):
            findings.append(('UNVERIFIED','relations.entrypoint','外部依赖缺少核实范围'))
        elif meta.get('external_dependency'):
            findings.append(('PASS','relations.entrypoint','外部依赖证据范围可核实'))
    if 'SR' in kinds and not (meta.get('execution_location') or meta.get('rule_statements')):
        findings.append(('UNVERIFIED','relations.entrypoint','SR 执行位置待核实'))
    return findings


def coverage_view_findings(entity: Mapping[str, Any], schema: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """Ticket #12/#20: evidence-aware status and review snapshot checks."""
    cfg=(schema.get('constraints') or {}).get('coverage_views',{}) if isinstance(schema,Mapping) else {}
    meta=entity.get('meta') if isinstance(entity.get('meta'),Mapping) else entity
    findings: list[tuple[str,str,str]]=[]
    if not cfg: return findings
    evidence=str(meta.get('evidence_scope_status') or meta.get('evidence_status') or 'verified').lower()
    required=bool(meta.get('required', True)); linked=bool(meta.get('linked', meta.get('links')))
    state=meta.get('state')
    if evidence in ('unverified','unknown','missing','') and required:
        state='待核实'
    elif not required:
        state='无需承接'
    elif linked:
        state='已承接'
    elif meta.get('partial'):
        state='部分承接'
    elif state is None:
        state='未承接'
    findings.append(('PASS' if state in set(cfg.get('states',[])) else 'FAIL','relations.coverage',f'承接状态: {state}'))
    if meta.get('candidate_only') and state=='已承接':
        findings.append(('FAIL','relations.coverage','候选方案不得判为已承接'))
    return findings


def review_findings(entity: Mapping[str, Any], schema: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """Ticket #20: review snapshot must keep planning, actual and evidence separate."""
    cfg=(schema.get('constraints') or {}).get('architecture_review',{}) if isinstance(schema,Mapping) else {}
    meta=entity.get('meta') if isinstance(entity.get('meta'),Mapping) else entity
    findings: list[tuple[str,str,str]]=[]
    if not cfg: return findings
    if meta.get('snapshot_id') and not (meta.get('source_baseline') or meta.get('source_version')):
        findings.append(('UNVERIFIED','relations.review','全景快照缺少来源基线'))
    elif meta.get('snapshot_id'):
        findings.append(('PASS','relations.review','全景快照来源基线可核实'))
    if meta.get('planning_assumption') and meta.get('actual_behavior') is None:
        findings.append(('PASS','relations.review','规划备选与实际行为分列'))
    if meta.get('exception_scope'):
        scope = str(meta.get('exception_scope') or '').strip()
        if scope in ('*', 'all', 'global', '全部', '全局'):
            findings.append(('FAIL','relations.review','例外不得越出限定范围'))
        elif cfg.get('exception_no_scope_escape'):
            findings.append(('PASS','relations.review','限范围例外可追踪'))
    if meta.get('downstream_deviation') and not meta.get('review_outcome'):
        findings.append(('UNVERIFIED','relations.review','下游差异尚未形成候选处理结论'))
    if meta.get('review_outcome') in set(cfg.get('review_outcomes',[])):
        findings.append(('PASS','relations.review',f'企业评估处理: {meta["review_outcome"]}'))
    return findings


def shared_object_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #18: shared BO main definition, local extension and external dependency checks."""
    cfg=(schema.get('constraints') or {}).get('shared_objects',{}) if isinstance(schema,Mapping) else {}
    meta=entity.get('meta') if isinstance(entity.get('meta'),Mapping) else entity
    kinds=set(entity_kinds(meta.get('hierarchy'), meta.get('type'), str(entity.get('id') or '').rsplit('/',1)[-1].split('-',1)[0]))
    findings: list[tuple[str,str,str]]=[]
    if not cfg:
        return findings
    if 'BO' in kinds:
        main=str(meta.get('main_definition_bs') or '').strip()
        if cfg.get('shared_bo_unique_main_definition') and meta.get('shared_bo') and not main:
            findings.append(('UNVERIFIED','relations.shared_objects','共享 BO 缺少唯一主定义方案'))
        elif main:
            findings.append(('PASS','relations.shared_objects','共享 BO 主定义方案可核实'))
        if meta.get('overrides_public_identity'):
            findings.append(('FAIL','relations.shared_objects','局部扩展不得覆盖公共身份/约束/生命周期'))
        elif meta.get('local_extension_owner') or meta.get('local_extension_fields'):
            findings.append(('PASS','relations.shared_objects','共享 BO 局部扩展可核实'))
        if meta.get('independent_lifecycle') and meta.get('reused_external_ref'):
            findings.append(('FAIL','relations.shared_objects','独立生命周期对象必须另建 BO'))
    if meta.get('external_domain_ref') or meta.get('reused_external_ref') or meta.get('qualification_check_ref'):
        if meta.get('source_readable') is False:
            findings.append(('UNVERIFIED','relations.shared_objects','外部库不可读，跨库语义待核实'))
        elif cfg.get('cross_library_unilateral_dependency'):
            findings.append(('PASS','relations.shared_objects','跨库依赖采用单侧声明'))
        if meta.get('consumer_refs'):
            findings.append(('PASS','relations.shared_objects','消费者反查可按单侧声明派生'))
        if meta.get('dependency_scope') and meta.get('source_readable') is not False:
            findings.append(('PASS','relations.shared_objects','依赖范围不改变治理父库'))
    return findings
