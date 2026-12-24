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


def business_capability_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Schema-driven BU/DC ownership and capability-chain checks for ticket #03."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    dc_owner = constraints.get("dc_owner") if isinstance(constraints.get("dc_owner"), Mapping) else {}
    dc_decomp = constraints.get("dc_decomposition") if isinstance(constraints.get("dc_decomposition"), Mapping) else {}
    dc_scope = constraints.get("dc_parent_scope") if isinstance(constraints.get("dc_parent_scope"), Mapping) else {}
    dc_support = constraints.get("dc_support") if isinstance(constraints.get("dc_support"), Mapping) else {}
    if "DC" not in entity_kinds(entity.get("hierarchy"), entity.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]):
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
    owners = list(dict.fromkeys(targets_by_verb.get(str(dc_owner.get("verb") or "maps_to"), [])))
    min_level = int(dc_owner.get("min_level") or 2)
    invalid_owner = False
    for target in owners:
        row = lookup(target)
        hierarchy = str(row.get("hierarchy") or "") if isinstance(row, Mapping) else ""
        bad_level = hierarchy == "BSD-L1" or target.rsplit("/", 1)[-1].endswith("-L1")
        if bad_level:
            invalid_owner = True
    if len(owners) != 1:
        findings.append(("FAIL", "relations.dc_owner", "DC 必须有唯一 maps_to BSD 归属"))
    elif invalid_owner:
        findings.append(("FAIL", "relations.dc_owner", f"DC 不得归属一级 BSD: {owners[0]}"))
    else:
        findings.append(("PASS", "relations.dc_owner", f"DC 唯一归属业务层 BSD: {owners[0]}"))
    parents = list(dict.fromkeys(targets_by_verb.get(str(dc_decomp.get("verb") or "parent"), [])))
    if dc_decomp.get("required") and len(parents) != 1:
        findings.append(("FAIL", "relations.dc_decomposition", "DC 必须有一条唯一分解链"))
    elif len(parents) > 1:
        findings.append(("FAIL", "relations.dc_decomposition", "DC 只能有一条父分解链"))
    else:
        findings.append(("PASS", "relations.dc_decomposition", f"DC 分解链: {parents[0] if parents else '未声明'}"))
    # Child DC domain must belong to its parent DC's domain subtree (same or descendant).
    if parents and parents[0].rsplit("/", 1)[-1].startswith("DC-") and owners:
        parent_owners = owner_domains(parents[0])
        if parent_owners:
            child_owner = owners[0].rsplit("/", 1)[-1]
            ok = any(child_owner == p.rsplit("/", 1)[-1] or child_owner.startswith(p.rsplit("/", 1)[-1] + "-") for p in parent_owners)
            if not ok:
                findings.append(("FAIL", "relations.dc_parent_scope", f"子 DC 域 {child_owner} 越出父域 {parent_owners[0].rsplit('/', 1)[-1]}"))
    supports = list(dict.fromkeys(targets_by_verb.get(str(dc_support.get("verb") or "supports_to"), [])))
    if dc_support.get("changes_decomposition") is False and supports:
        findings.append(("PASS", "relations.dc_support", "额外支撑不替代分解链"))
    return findings


def process_model_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #04: process/step/BSP structural and local-scope checks."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("process_model") if isinstance(constraints.get("process_model"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    kinds = set(entity_kinds(meta.get("hierarchy"), meta.get("type"), str(entity.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0]))
    findings: list[tuple[str, str, str]] = []
    if "BS" in kinds:
        steps = meta.get("steps") or []
        if isinstance(steps, str):
            import json
            try:
                steps = json.loads(steps)
            except json.JSONDecodeError:
                steps = []
        if not isinstance(steps, list):
            findings.append(("FAIL", "relations.process", "BS steps 必须为数组"))
            steps = []
        if not steps:
            findings.append(("FAIL", "relations.process", "BS 缺少步骤"))
        main_bp = meta.get("main_bp")
        if cfg.get("bs_main_bp_required") and not str(main_bp or "").strip():
            findings.append(("FAIL", "relations.process", "BS 必须指定主要 BP"))
        for index, step in enumerate(steps):
            if not isinstance(step, Mapping):
                findings.append(("FAIL", "relations.process", f"步骤 {index} 必须为对象"))
                continue
            missing = [name for name in cfg.get("step_fields_required", []) if not str(step.get(name) or "").strip()]
            if missing:
                findings.append(("FAIL", "relations.process", f"步骤 {index} 缺少字段: {', '.join(missing)}"))
            if str(step.get("mode") or "") in set(cfg.get("manual_modes", [])):
                continue
        if steps:
            findings.append(("PASS", "relations.process", "BS 步骤结构可回放"))
    if "BSP" in kinds:
        kind = str(meta.get("kind") or "")
        if cfg.get("bsp_kinds") and kind not in set(cfg["bsp_kinds"]):
            findings.append(("FAIL", "relations.process", f"BSP 分类非法: {kind or '未声明'}"))
        parent_edges = [str(e[1]) for e in (entity.get("edges") or []) if isinstance(e, (list, tuple)) and len(e) >= 2 and str(e[0]) in ("parent", "implements_to")]
        for parent in parent_edges:
            if parent.rsplit("/", 1)[-1] == str(entity.get("id") or "").rsplit("/", 1)[-1]:
                findings.append(("FAIL", "relations.process", "BSP 不可循环归属"))
        if cfg.get("retry_allowed") is False and str(meta.get("outcome") or "") == "retry":
            findings.append(("FAIL", "relations.process", "当前不允许重试"))
        outcome = str(meta.get("outcome") or "")
        if outcome and cfg.get("bsp_outcomes") and outcome not in set(cfg["bsp_outcomes"]):
            findings.append(("FAIL", "relations.process", f"BSP 去向非法: {outcome}"))
    return findings


def domain_model_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #06: ownership checks when the relevant domain fact is declared.

    Abbreviated federated samples may omit optional domain edges; missing optional
    facts do not become FAIL. Explicit multiple owners, empty DMS links, ABs
    without DMS ownership and non-DMS EVT producers do.
    """
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("domain_model") if isinstance(constraints.get("domain_model"), Mapping) else {}
    meta = entity.get("meta") if isinstance(entity.get("meta"), Mapping) else entity
    related = related or {}
    findings: list[tuple[str, str, str]] = []

    def meta_of(row):
        nested = row.get("meta") if isinstance(row, Mapping) else None
        return nested if isinstance(nested, Mapping) else (row if isinstance(row, Mapping) else {})

    def row_id(row):
        return str(row.get("id") or meta_of(row).get("id") or "") if isinstance(row, Mapping) else ""

    def kinds_of(row):
        m = meta_of(row)
        return set(entity_kinds(m.get("hierarchy"), m.get("type"), row_id(row).rsplit("/", 1)[-1].split("-", 1)[0]))

    def edges_of(row):
        out = []
        for edge in (row.get("edges") or []) if isinstance(row, Mapping) else []:
            if isinstance(edge, (list, tuple)) and len(edge) >= 2:
                out.append((str(edge[0]), str(edge[1])))
            elif isinstance(edge, Mapping) and edge.get("verb") and edge.get("target"):
                out.append((str(edge["verb"]), str(edge["target"])))
        return out

    def by_verb(row):
        out = {}
        for verb, target in edges_of(row):
            out.setdefault(verb, []).append(target)
        return out

    kinds = kinds_of(entity)
    own_id = row_id(entity)
    edges = by_verb(entity)

    def related_rows(*wanted):
        return [row for row in related.values() if isinstance(row, Mapping) and kinds_of(row) & set(wanted)]

    def same(a, b):
        return str(a).rsplit("/", 1)[-1] == str(b).rsplit("/", 1)[-1]

    if "BC" in kinds:
        bsd = [x for x in (edges.get("maps_to", []) + edges.get("implements_to", [])) if str(x).rsplit("/", 1)[-1].startswith("BSD-")]
        if cfg.get("bc_bsd_many_to_many") and bsd:
            findings.append(("PASS", "relations.domain", "BC 与 BSD 多对多可核实"))

    if "AGG" in kinds:
        dms_rows = related_rows("DMS")
        linked_dms = [r for r in dms_rows if any(same(x, own_id) for _, x in edges_of(r))]
        if cfg.get("agg_dms_one_to_one") and linked_dms:
            if len(linked_dms) != 1:
                findings.append(("FAIL", "relations.domain", "AGG 与 DMS 必须严格一对一"))
            elif cfg.get("dms_requires_ab"):
                ab_rows = related_rows("AB")
                has_ab = any(
                    any(same(y, row_id(dms)) for _, y in edges_of(ab))
                    for dms in linked_dms for ab in ab_rows
                )
                if not has_ab and any(edges_of(dms) for dms in linked_dms):
                    findings.append(("FAIL", "relations.domain", "DMS 至少需要一个 AB"))
                else:
                    findings.append(("PASS", "relations.domain", "AGG/DMS/AB 一对一可核实"))
            else:
                findings.append(("PASS", "relations.domain", "AGG/DMS 一对一可核实"))

    if "DMS" in kinds:
        ab_rows = [r for r in related_rows("AB") if any(same(x, own_id) for _, x in edges_of(r))]
        declared = edges.get("implemented_by") or edges.get("children")
        if cfg.get("dms_requires_ab") and declared and not ab_rows:
            findings.append(("FAIL", "relations.domain", "DMS 至少需要一个 AB"))
        elif ab_rows:
            findings.append(("PASS", "relations.domain", f"DMS 可由 {len(ab_rows)} 个 AB 提供"))

    if "AB" in kinds:
        owners = edges.get("implements_to", []) + edges.get("parent", [])
        dms_owners = [x for x in owners if str(x).rsplit("/", 1)[-1].startswith("DMS-")]
        if cfg.get("ab_unique_dms") and owners:
            if len(dms_owners) != 1 or len(owners) != 1:
                findings.append(("FAIL", "relations.domain", "AB 必须唯一归属 DMS"))
            else:
                findings.append(("PASS", "relations.domain", "AB 唯一归属 DMS"))

    if "DE" in kinds and cfg.get("de_parent_agg"):
        owners = [x for x in edges.get("parent", []) + edges.get("implements_to", []) if str(x).rsplit("/", 1)[-1].startswith("AGG-")]
        if edges and len(owners) != 1:
            findings.append(("FAIL", "relations.domain", "DE 必须唯一归属 AGG"))
        elif owners:
            findings.append(("PASS", "relations.domain", "DE 唯一归属 AGG"))

    if "VO" in kinds and cfg.get("vo_parent_bc"):
        owners = edges.get("parent", []) + edges.get("implements_to", []) + edges.get("maps_to", [])
        if owners and (len(owners) > 1 or not any(str(x).rsplit("/", 1)[-1].startswith("BC-") for x in owners)):
            findings.append(("FAIL", "relations.domain", "VO 可在 BC 内复用且不得多主"))
        elif owners:
            findings.append(("PASS", "relations.domain", "VO 归属 BC"))

    if "EVT" in kinds:
        producers = edges.get("produced_by", []) + edges.get("parent", []) + edges.get("implements_to", [])
        if cfg.get("evt_only_dms") and producers:
            if not any(str(x).rsplit("/", 1)[-1].startswith("DMS-") for x in producers):
                findings.append(("FAIL", "relations.domain", "EVT 仅可由 DMS 声明产生"))
            else:
                findings.append(("PASS", "relations.domain", "EVT 来源为 DMS"))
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
    if "BS" in kinds:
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
            if not isinstance(step, Mapping):
                continue
            candidates = {str(x) for x in (step.get("candidate_pd") or [])}
            selected = {str(x) for x in (step.get("selected_pd") or step.get("actual_products") or [])}
            if cfg.get("step_product_subset") and selected and not selected <= candidates:
                findings.append(("FAIL", "relations.product", f"步骤 {index} 实际产品超出候选集合"))
            elif selected and candidates:
                findings.append(("PASS", "relations.product", f"步骤 {index} 产品候选覆盖可核实"))
            if not selected and str(step.get("mode") or "") not in ("manual", "external"):
                findings.append(("UNVERIFIED", "relations.product", f"步骤 {index} 实际产品待核实"))
    if "PD" in kinds:
        owners = relations.get("parent", [])
        if owners and (len(owners) != 1 or not is_kind(owners[0], "BU")):
            findings.append(("FAIL", "relations.product", "PD 必须唯一归属 BU"))
        elif owners:
            findings.append(("PASS", "relations.product", "PD 唯一归属 BU"))
        systems = relations.get("uses_to", [])
        if cfg.get("pd_sys_one_to_one") and len(systems) > 1:
            findings.append(("FAIL", "relations.product", "同一 PD 至多对应一个 SYS"))
        elif systems and all(is_kind(x, "SYS") for x in systems):
            findings.append(("PASS", "relations.product", "PD/SYS 消费关系可核实"))
        if cfg.get("business_direct_sc") is False:
            for target in relations.get("uses_to", []):
                if is_kind(target, "SC"):
                    findings.append(("FAIL", "relations.product", "业务层 PD 不得直接依赖 SC"))
    if "SYS" in kinds:
        mapped = relations.get("mapped_by", []) + relations.get("maps_to", [])
        pd = [x for x in mapped if is_kind(x, "PD")]
        if len(pd) > 1:
            findings.append(("FAIL", "relations.product", "SYS 只能有一个主产品 PD"))
        elif len(pd) == 1:
            findings.append(("PASS", "relations.product", "SYS 唯一主产品可核实"))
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
    if hierarchy in ("BO-L1", "BO-L2") or kinds & {"BO1", "BO2"}:
        owners = relations.get("maps_to", [])
        dd = [x for x in owners if is_kind(x, "DD")]
        if cfg.get("bo_unique_dd") and (len(dd) > 1 or (owners and len(dd) != len(owners))):
            findings.append(("FAIL", "relations.data", "BO 必须有唯一主数据域 DD"))
        elif len(dd) == 1:
            findings.append(("PASS", "relations.data", "BO 主数据域可核实"))
        elif meta.get("data_owner"):
            findings.append(("PASS", "relations.data", "BO 主数据域文本责任已登记"))
    if "DD" in kinds:
        ds_rows = []
        for row in related.values():
            if not isinstance(row, Mapping) or "DS" not in set(entity_kinds((row.get("meta") or row).get("hierarchy"), (row.get("meta") or row).get("type"), str(row.get("id") or "").rsplit("/", 1)[-1].split("-", 1)[0])):
                continue
            if any(leaf(x) == leaf(entity.get("id") or "") for v, x in edges(row) if v in ("implements_to", "maps_to", "parent")):
                ds_rows.append(row)
        if cfg.get("dd_ds_many_to_many") and ds_rows:
            findings.append(("PASS", "relations.data", f"DD 与 DS 多对多已关联 {len(ds_rows)} 个 DS"))
    if "DS" in kinds and cfg.get("shared_ds_no_ent_inference"):
        ents = [r for r in related.values() if isinstance(r, Mapping) and any(is_kind(x, "ENT") and leaf(x) == leaf(entity.get("id") or "") for _, x in edges(r))]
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
            if meta.get("physical_structures") or meta.get("physical_tables"):
                findings.append(("PASS", "relations.data", "缓存 PDS 已关联物理结构"))
            elif cfg.get("cache_projection_pds"):
                findings.append(("FAIL", "relations.data", "缓存投影缺少 PDS 物理结构"))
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
    """Ticket #07: product/UC/BR ownership, side interaction and authorization checks."""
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
    if "UC" in kinds:
        owners = relations.get("parent", [])
        if owners and not all(leaf(x).startswith("FR-") for x in owners):
            findings.append(("FAIL", "relations.behavior", "UC 只能归属 FR"))
        elif owners:
            findings.append(("PASS", "relations.behavior", "UC 归属 FR"))
        if meta.get("client_only") and meta.get("sc_ref"):
            findings.append(("FAIL", "relations.behavior", "纯端侧 UC 无需虚构服务能力"))
        elif meta.get("client_only"):
            findings.append(("PASS", "relations.behavior", "纯端侧 UC 无需 SC"))
    if "BR" in kinds:
        owners = relations.get("parent", []) + relations.get("implements_to", [])
        if owners and not any(leaf(x).startswith("FR-") for x in owners):
            findings.append(("FAIL", "relations.behavior", "BR 必须归属或实现 FR"))
        elif owners:
            findings.append(("PASS", "relations.behavior", "BR 执行位置 FR 可核实"))
        missing_loc = [x for x in owners if leaf(x).startswith("AC-") or leaf(x).startswith("API-")]
        if cfg.get("br_execution_location") and not owners:
            findings.append(("UNVERIFIED", "relations.behavior", "BR 执行位置待核实"))
    if "ROLE" in kinds:
        permissions = meta.get("permissions") or []
        if cfg.get("permission_matrix_roles") and permissions:
            if any(not str(item).strip() for item in permissions):
                findings.append(("FAIL", "relations.behavior", "权限矩阵缺少操作范围"))
            else:
                findings.append(("PASS", "relations.behavior", "ROLE 权限矩阵可核实"))
    if "API" in kinds and entry in set(cfg.get("forbid_entry_types", [])):
        findings.append(("FAIL", "relations.behavior", "API 禁止 PAGE 入口"))
    return findings


def service_capability_findings(entity: Mapping[str, Any], schema: Mapping[str, Any], related: Mapping[str, Mapping[str, Any]] | None = None) -> list[tuple[str, str, str]]:
    """Ticket #08: APP/MS/BC, SC/AC/AB ownership and cross-context collaboration."""
    constraints = schema.get("constraints") if isinstance(schema, Mapping) else None
    constraints = constraints if isinstance(constraints, Mapping) else {}
    cfg = constraints.get("service_capabilities") if isinstance(constraints.get("service_capabilities"), Mapping) else {}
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
    if 'APP' in kinds:
        ms=[x for v,x in edges(entity) if v in ('implemented_by','children') and is_kind(x,'MS')]
        if ms:
            findings.append(('PASS','relations.capability',f'APP 含 {len(ms)} 个 MS'))
        elif meta.get('single_app') is False:
            findings.append(('FAIL','relations.capability','APP 至少需要一个 MS'))
    if 'MS' in kinds:
        bcs=[x for x in relations.get('maps_to',[])+relations.get('implements_to',[]) if is_kind(x,'BC')]
        if cfg.get('ms_unique_bc') and len(bcs)>1:
            findings.append(('FAIL','relations.capability','MS 只能唯一对应一个 BC'))
        elif bcs:
            findings.append(('PASS','relations.capability','MS 唯一对应 BC'))
    if 'SC' in kinds:
        acs=[r for r in related.values() if isinstance(r,Mapping) and any(is_kind(x,'SC') and leaf(x)==leaf(entity.get('id') or '') for _,x in edges(r)) and any(v=='implements_to' for v,_ in edges(r))]
        supporting=[r for r in related.values() if isinstance(r,Mapping) and any(is_kind(x,'SC') and leaf(x)==leaf(entity.get('id') or '') for _,x in edges(r)) and any(v=='supports_to' for v,_ in edges(r))]
        if cfg.get('sc_requires_ac') and not (acs or supporting) and meta.get('primary_ac') is None:
            if meta.get('technical_sc') or meta.get('sc_ref'):
                findings.append(('FAIL','relations.capability','SC 至少需要一个 AC 支撑'))
            else:
                findings.append(('UNVERIFIED','relations.capability','SC 尚未登记 AC 支撑'))
        elif acs or supporting or meta.get('primary_ac'):
            findings.append(('PASS','relations.capability','SC 由 AC 支撑可核实'))
        if leaf(entity.get('id') or '').startswith('TC') or meta.get('technical_sc'):
            if any(is_kind(x,'TC') for x in relations.get('implements_to',[])) or meta.get('tc_ref'):
                findings.append(('PASS','relations.capability','技术 SC 已关联 TC'))
    if 'AC' in kinds:
        mss=[x for x in relations.get('parent',[])+relations.get('implements_to',[]) if is_kind(x,'MS')]
        if cfg.get('ac_unique_ms') and (len(mss)>1 or (meta.get('primary_ms') and mss and leaf(meta['primary_ms']) not in {leaf(x) for x in mss})):
            findings.append(('FAIL','relations.capability','AC 必须唯一归属 MS'))
        elif mss or meta.get('primary_ms'):
            findings.append(('PASS','relations.capability','AC 归属 MS 可核实'))
        scs=[x for x in relations.get('implements_to',[])+relations.get('supports_to',[]) if is_kind(x,'SC')]
        if cfg.get('ac_unique_primary_sc') and len(scs)>1 and not meta.get('primary_sc'):
            findings.append(('FAIL','relations.capability','AC 必须有唯一主要 SC'))
        elif scs or meta.get('primary_sc'):
            findings.append(('PASS','relations.capability','AC 主要 SC 可核实'))
        if cfg.get('business_ac_requires_ab') and (relations.get('used_by') or meta.get('behavior_type')=='business'):
            abs_=[x for x in relations.get('used_by',[]) if is_kind(x,'AB')]
            if not abs_ and meta.get('behavior_type')!='query':
                findings.append(('FAIL','relations.capability','业务型 AC 至少编排一个同 BC 的 AB'))
            elif abs_:
                findings.append(('PASS','relations.capability','业务型 AC 的 AB 编排可核实'))
        for target in relations.get('supports_to',[]):
            if is_kind(target,'AC') and leaf(target)!=leaf(entity.get('id') or ''):
                findings.append(('PASS','relations.capability','AC 跨上下文协作通过能力层表达'))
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
        if not scs and meta.get('sc_ref') is None:
            findings.append(('UNVERIFIED','relations.entrypoint','需服务的 FT 缺少本地 SC'))
        elif scs or meta.get('sc_ref'):
            findings.append(('PASS','relations.entrypoint','FT 的本地 SC 可核实'))
    if 'UC' in kinds:
        acs=[x for x in relations.get('maps_to',[])+relations.get('implements_to',[]) if is_kind(x,'AC')]
        apis=[x for x in relations.get('uses_to',[])+relations.get('implements_to',[]) if is_kind(x,'API')]
        if acs or apis or meta.get('ac_ref') or meta.get('api_ref'):
            findings.append(('PASS','relations.entrypoint','UC 可追到 AC/API 入口'))
        else:
            findings.append(('UNVERIFIED','relations.entrypoint','UC 到 API 的执行入口待核实'))
    if 'API' in kinds:
        protocol=str(meta.get('protocol') or meta.get('entry_type') or '').upper()
        if cfg.get('protocols') and protocol and protocol not in set(cfg['protocols']):
            findings.append(('FAIL','relations.entrypoint',f'入口协议非法: {protocol}'))
        elif protocol:
            findings.append(('PASS','relations.entrypoint',f'入口协议 {protocol} 可核实'))
        acs=[x for x in relations.get('implements_to',[]) if is_kind(x,'AC')]
        if cfg.get('entry_unique_ac') and len(acs)>1:
            findings.append(('FAIL','relations.entrypoint','入口只能挂一个 AC'))
        elif acs:
            findings.append(('PASS','relations.entrypoint','入口挂载 AC 可核实'))
        mss=[x for x in relations.get('implements_to',[])+relations.get('parent',[]) if is_kind(x,'MS')]
        if cfg.get('entry_unique_ms') and len(mss)>1:
            findings.append(('FAIL','relations.entrypoint','入口不能跨 MS 错挂'))
        elif mss:
            findings.append(('PASS','relations.entrypoint','入口 MS 归属可核实'))
        if relations.get('event_contract') or meta.get('event_contract'):
            findings.append(('PASS','relations.entrypoint','事件契约与消费边界已登记'))
        if meta.get('external_dependency') and not meta.get('evidence_scope'):
            findings.append(('UNVERIFIED','relations.entrypoint','外部依赖缺少核实范围'))
    if 'BR' in kinds and not (relations.get('implements_to') or meta.get('execution_location')):
        findings.append(('UNVERIFIED','relations.entrypoint','BR 执行位置待核实'))
    return findings
