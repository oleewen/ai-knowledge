"""按显式给出的逻辑库范围只读预览迁移。"""
from collections import defaultdict
import argparse
import json
import re
from pathlib import Path

from ._context import resolve
from ._markdown import prose_only
from .relations import parse
from modules.knowledge.instance.document import markdown
from modules.knowledge.ontology.model.profile import SCHEMA_PATH, parse_ontology_profile
from modules.knowledge.ontology.query.business_solution import migration_preview


def records(roots, errors):
    for root in sorted({path.resolve() for path in roots}):
        config = resolve(root)
        bundle = Path(config["bundle"]) / "knowledge"
        if not bundle.is_dir() or not bundle.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"知识库不可读或越界 {bundle}")
        for path in markdown.iter_bundle_markdown_files(bundle):
            if path.is_symlink():
                continue
            try:
                meta, body = markdown.parse_frontmatter(path.read_text())
                profile = meta.get("ontology", meta)
                if "ontology" not in meta and "id" not in meta:
                    continue
                if not isinstance(profile, dict) or not isinstance(profile.get("id"), str) or not profile["id"]:
                    raise ValueError("实体身份缺失或非法")
                if not isinstance(profile.get("type", ""), str):
                    raise ValueError("实体类型非法")
            except (OSError, ValueError) as exc:
                errors.append(dict(id=path.stem, path=str(path), reason=str(exc)))
                continue
            yield dict(id=profile["id"], meaning=profile.get("type", ""),
                       source_version=profile.get("model_version"), metadata=meta,
                       layer=config["layer"], path=str(path), body=body)


BS_TYPES = {
    "业务服务": "Business Service", "业务场景": "Business Scenario",
    "业务板块": "Business Segment", "板块": "Business Segment",
}


LEGACY_TYPES = {
    "ROLE": {"Role", "Responsibility Role", "角色", "职责角色"},
    "UR": {"User Role", "用户角色", "职责角色"},
    "MDG": {"Master Data Group", "Master Data Governance", "Data Domain", "数据域"},
    "DD": {"Data Domain", "数据域"},
    "BSD": {"Business Subdomain", "业务子域"},
    "TPL": {"Technical Platform", "Technology Platform", "技术平台"},
    "TS": {"Technical Service", "Technology Service", "技术服务"},
    "BSP": {"Business Subprogram", "Business Subprocess", "业务子流程"},
}


POLICIES = {"业务政策", "政策", "Policy", "policy", "Policy Rule", "业务规则"}
SYSTEM_RULES = {"系统规则", "System Rule"}
ENTITY_DEFINITIONS = POLICIES | SYSTEM_RULES | set(BS_TYPES) | set(BS_TYPES.values()) | {
    "Business Rule", "business rule", "独立流程", "局部控制"
} | set().union(*LEGACY_TYPES.values())


def propose(item, edges, known):
    key = item["id"]
    kind, _, suffix = key.partition("-")
    version = item["source_version"]
    if version == "v2":
        try:
            parse_ontology_profile(item["metadata"])
        except ValueError as exc:
            return None, [{"id": key, "reason": str(exc)}]
        return None, []
    if version != "v1" and (version or kind in {
        "BS", "BR", "ROLE", "UR", "BSP", "TPL", "TS", "MDG", "BSD", "DD"
    }):
        return None, [{"id": key, "reason": "来源模型版本缺失或未知"}]
    definitions = set(re.findall(r"^定义[：:] *(.+?) *$", prose_only(item["body"]), re.M))
    if item["meaning"] in {"Stage", "阶段编号", "Step", "Task"}:
        if definitions & ENTITY_DEFINITIONS:
            return None, [{"id": key, "reason": "阶段编号与正文实体定义冲突"}]
        return None, []
    if kind in LEGACY_TYPES and item["meaning"] not in LEGACY_TYPES[kind]:
        return None, [{"id": key, "reason": f"{kind} 旧类型语义待核实"}]
    policy = kind == "BR" and bool((definitions | {item["meaning"]}) & POLICIES)
    if kind == "BR" and not policy and item["meaning"] not in {
        "Business Rule", "System Rule", "系统规则", "business rule", "policy"
    }:
        return None, [{"id": key, "reason": "BR 缺少政策或系统规则依据"}]
    if policy and (SYSTEM_RULES & (definitions | {item["meaning"]})):
        return None, [{"id": key, "reason": "系统规则和业务政策需拆分"}]
    if kind == "BS":
        meanings = {BS_TYPES.get(value, value) for value in definitions | {item["meaning"]}
                    if value in BS_TYPES or value in BS_TYPES.values()}
        if len(meanings) != 1:
            return None, [{"id": key, "reason": "BS 定义缺失或冲突"}]
        item = dict(item, meaning=meanings.pop())
    if kind == "BSP" and not definitions & {"独立流程", "局部控制"}:
        return None, [{"id": key, "reason": "需核实独立流程或局部控制"}]
    if len(definitions & {"独立流程", "局部控制"}) > 1:
        return None, [{"id": key, "reason": "流程定义冲突"}]
    candidate = dict(item, layer="business", meaning="policy") if policy else item
    result = migration_preview([candidate])
    if not result["mappings"]:
        return None, result["blockers"]
    row = result["mappings"][0]
    owner = {"BSD": "enterprise", "DD": "system", "MDG": "system",
             "BS": "enterprise" if row["target"] == key else "business",
             "BR": "system" if row["target"].startswith("SR-") else "business"}
    row.update(layer=item["layer"], path=item["path"], meaning=item["meaning"],
               target_layer=None if row["target"] == "未定" else owner.get(kind, "business"))
    blockers = result["blockers"]
    if policy and item["layer"] != "business":
        blockers.append({"id": key, "reason": "业务政策需从系统拆出，确认业务主定义"})
    if kind in {"MDG", "DD", "BSD"}:
        blockers.append({"id": key, "reason": "需确认目标层唯一主定义库"})
    if kind in {"TPL", "TS", "BSP"}:
        host = "BP" if kind == "BSP" else "PD"
        parents = {target for verb, target, _ in edges
                   if verb == "parent" and target.startswith(host + "-")}
        if kind == "BSP" and "独立流程" in definitions:
            row.update(target="BP-" + suffix, reason="正文定义为独立流程")
            blockers = []
        elif len(parents) == 1 and parents <= known:
            parent = next(iter(parents))
            row.update(target=f"{parent}#{key}", reason=f"按 parent 归入 {parent} 内嵌结构")
            if kind == "BSP" and "局部控制" in definitions:
                blockers = []
    return row, blockers


# 机器契约中除 *_ref(s) 外，直接持有身份或内嵌引用的字段。
REFERENCE_FIELDS = set("""
    responsible_role role owner_role process_role actor execution_actor main_bp main_definition_bs
    steps step_definitions object_transition_refs composition stages value_stages relations dc bo_actions object_actions
    events triggers behaviors transitions target candidate_pd selected_pd actual_products
    physical_tables physical_structures primary_sc supporting_sc primary_ms primary_ac orchestrated_ab
    consumers participants supported_ecs supporting_ecs shared_ec implementation_systems consumer_systems
    ec_assignments primary_capability applies_to_bu ab_bc bc requires_ab cross_bc_target shared_ft shared_fr
    shared_bo trigger_events business_domain parent_domain principal_dc independent_rule affected_objects
    identity_contract dimension_mapping dimensions handoff_context extension_points extension_bindings extension_host default_behavior technical_capabilities
    business_rule system_rule business_event message_entry authoritative_source projection_target db_system
    candidate_of impact_target impact_consumers process_reference activity_id activity_rule event_consumers
    event_producer business_rules objects supports_product provides_service quality_requirements solution_facts
    consumer_refs_external table_refs_full service_catalog_entries permission_matrix entity_mapping system_mapping
""".split())


def _identities(value):
    if isinstance(value, str):
        if value.lstrip().startswith(("[", "{")):
            try:
                value = json.loads(value)
            except ValueError:
                return
        else:
            yield value.partition("#")[0]
    if isinstance(value, list):
        for child in value:
            yield from _identities(child)
    elif isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _identities(child)


def _metadata_edges(metadata, fields, origins):
    profile = metadata.get("ontology", metadata)
    for field in sorted(fields.intersection(profile)):
        for target in sorted(set(_identities(profile[field])).intersection(origins)):
            yield field, target, "frontmatter"


def preview(roots):
    report = migration_preview([])
    items = list(records(roots, report["blockers"]))
    origins = defaultdict(list)
    for item in items:
        origins[item["id"]].append(item["path"])
    known = {key for key, paths in origins.items() if len(paths) == 1}
    properties = json.loads(SCHEMA_PATH.read_text())["properties"]
    fields = {name for name in properties["meta"]
              if name.endswith(("_ref", "_refs")) or name in REFERENCE_FIELDS}
    fields.update(properties["relations"])
    inbound = defaultdict(list)
    for item in items:
        item["edges"], _ = parse(item["body"], prose_only)
        metadata_edges = _metadata_edges(item["metadata"], fields, origins)
        for verb, target, section in (*item["edges"], *metadata_edges):
            inbound[target].append(dict(consumer=item["id"], path=item["path"],
                                        relation=verb, section=section))
    targets = defaultdict(list)
    for item in items:
        key = item["id"]
        row, blockers = propose(item, item["edges"], known)
        if key not in known:
            blockers.append({"id": key, "reason": "重复主定义", "paths": origins[key]})
        report["blockers"].extend(dict(b, path=item["path"]) for b in blockers)
        if not row and not blockers:
            report["unchanged"].append(key)
        if row:
            row["references"] = sorted({ref["consumer"] for ref in inbound[key]})
            report["mappings"].append(row)
            if row["target"] != "未定":
                targets[row["target"]].append(row)
        if (row or blockers) and inbound[key]:
            report["affected_references"].append(dict(source=key, references=inbound[key]))
    for target, rows in targets.items():
        for row in rows:
            if len(rows) > 1 or (target != row["source"] and target in origins):
                report["blockers"].append(dict(id=row["source"], path=row["path"],
                                               reason=f"目标身份冲突 {target}"))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    try:
        report = preview(parser.parse_args().roots)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return int(bool(report["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
