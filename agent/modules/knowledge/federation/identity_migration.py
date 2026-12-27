"""按显式给出的逻辑库范围只读预览迁移。"""
from collections import defaultdict
import argparse
import json
import re
from pathlib import Path

from ._context import LAYERS, digest, resolve
from ._markdown import prose_only
from .relations import ID, parse
from modules.knowledge.instance.document import markdown
from modules.knowledge.ontology.model.profile import SCHEMA_PATH, parse_ontology_profile
from modules.knowledge.ontology.query.business_solution import migration_preview


def archive_rows(path, text):
    active = False
    for number, line in enumerate(prose_only(text, keep_inline_code=True).splitlines(), 1):
        cells = [s.strip() for s in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(cells) != 3:
            active = False
        elif cells[:2] == ["主标题", "副标题"]:
            active = "归档" in cells[2]
        elif active and not re.fullmatch(r":?-+:?", cells[2]):
            yield dict(path=str(path), line=number, title=cells[0], subtitle=cells[1], delta=cells[2])


def records(roots, report, covered, mentions):
    snapshot = report["snapshot"]
    errors = report["blockers"]
    for root in sorted({path.resolve() for path in roots}):
        config = resolve(root)
        bundle = Path(config["bundle"]) / "knowledge"
        if not bundle.is_dir() or not bundle.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"知识库不可读或越界 {bundle}")
        covered.add(config["layer"])
        docs = bundle.parent
        snapshot["libraries"][str(root)] = dict(layer=config["layer"], docs=str(docs),
                                                 revision=config["source_revision"])
        for path in markdown.iter_bundle_markdown_files(docs):
            try:
                raw = path.read_bytes()
                text = raw.decode()
                snapshot["files"][str(path)] = dict(sha256=digest(raw), content=text)
                for identity in set(ID.findall(text)):
                    mentions[identity].add(str(path))
                    mentions[identity.split("/")[-1]].add(str(path))
                if not path.is_relative_to(bundle):
                    continue
                if path.parent == bundle / "overview":
                    report["archive_rows"].extend(archive_rows(path, text))
                    continue
                meta, body = markdown.parse_frontmatter(text)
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
            yield dict(sha256=digest(raw), id=profile["id"], meaning=profile.get("type", ""),
                       source_version=profile.get("model_version"), metadata=meta,
                       layer=config["layer"], path=str(path), body=body,
                       relative=path.relative_to(docs).as_posix(), docs=docs)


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


# 43 类来源层和语义都必须匹配。阶段编号不参与切换。
LEGACY_43 = {
    "PD": ("business", {"Product", "产品", "Technical Service", "技术服务型产品"}),
    "FR": ("system", {"Functional Requirement", "功能需求", "功能要求"}),
    "AC": ("application", {"Application Capability", "应用能力"}),
    "API": ("application", {"API", "API Endpoint", "Application Programming Interface", "应用接口"}),
    "SYS": ("application", {"Application Service", "应用服务"}),
    "DE": ("system", {"Domain Entity", "领域实体"}),
    "VO": ("system", {"Value Object", "值对象"}),
    "DMS": ("system", {"Domain Service", "领域服务"}),
}


def checked(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"缺失或非法的核实项 {pattern}")
    return value


def source_commit(review):
    try:
        return checked(review.get("source_version"), r"[0-9a-f]{8,40}")
    except ValueError as exc:
        raise ValueError("缺模型版本时 source_version 须为来源提交的 8 至 40 位小写十六进制标识") from exc


def reviewed_targets(item, kind, review):
    """One digest-bound decision per old definition, never an alias table."""
    key = item["id"]
    version = item["source_version"]
    if version is None and isinstance(review, dict):
        version = source_commit(review)
    elif version != "v1":
        raise ValueError("来源模型版本待核实")
    if item["meaning"] not in LEGACY_43[kind][1] | {kind}:
        raise ValueError("来源版本或实体语义待核实")
    if not isinstance(review, dict) or review.get("sha256") != item["sha256"]:
        raise ValueError("缺少本版本逐项核实依据或摘要不符")
    evidence = checked(review.get("evidence"), r".*\S.*")
    token = r"[A-Za-z0-9_-]+"

    def target(identity, layer, view, reason, **context):
        host, _, local = identity.partition("#")[0].rpartition("/")
        path = markdown.entity_relpath(view, local, path_parent=host or context.get("host"), bundle=layer)
        return dict(source=key, layer=item["layer"], path=item["path"], meaning=item["meaning"],
                    source_version=version, sha256=item["sha256"],
                    relations=item["edges"], target=identity, target_layer=layer,
                    target_path=path, reason=reason, evidence=evidence, **context)

    if kind == "PD":
        line = checked(review.get("line"), "PL-"+token)
        rows = [target(line, "business", "product", "产品线职责")]
        profile = item["metadata"].get("ontology", item["metadata"])
        if "service_catalog" in profile or "supply_mode" in profile:
            from .platform_supply import migrate_platform
            platform = migrate_platform(profile, line)
            rows[0]["parent"] = platform["parent"]
            return rows + [target(service, "business", "product", "服务条目")
                           for service in platform["services"]]
        if item["meaning"] in {"Technical Service", "技术服务型产品"}:
            services = review.get("services")
            if not isinstance(services, list) or not services or review.get("products"):
                raise ValueError("技术供给目录待核实")
            return rows + [target(line+"#"+checked(s, token), "business", "product", "服务条目")
                           for s in services]
        products = review.get("products")
        if not isinstance(products, dict) or not products:
            raise ValueError("需逐项核实 SYS 与产品")
        systems = {ref for _, ref, _ in item["edges"] if ref.startswith("SYS-")}
        if systems and systems != set(products):
            raise ValueError("核实清单与原 SYS 关系不一致")
        for system, product in sorted(products.items()):
            rows.append(target(checked(product, "PD-"+token), "system", "product", "按系统拆分产品",
                               system=checked(system, "SYS-"+token), line=line))
        return rows
    if kind == "FR":
        requirement = checked(review.get("requirement"), "FT-"+token+"#"+token)
        return [target(requirement, "system", "product", "要求内嵌")]
    if kind in {"DE", "VO", "DMS"}:
        return [target(checked(key, kind+"-"+token), "application", "business", "领域实现迁层",
                       aggregate=checked(review.get("aggregate"), "AGG-"+token))]
    host = checked(review.get("host"), "APP-"+token+"/MS-"+token)
    if kind == "API":
        primary = checked(review.get("primary"), "AS-"+token)
        parent, _, local = key.rpartition("/")
        if parent and parent != host:
            raise ValueError("原入口宿主与核实清单冲突")
        return [target(host+"/"+checked(local, "API-"+token), "application", "application",
                       "入口保留 MS 宿主", primary=host+"/"+primary)]
    operation = checked(review.get("operation"), "AS-"+token)
    rows = [target(host+"/"+operation, "application", "application", "操作执行")]
    if kind == "AC":
        capability = checked(review.get("capability"), "AC-"+token)
        rows.append(target(capability, "system", "application", "逻辑约束", host=host))
    return rows


def semantic_checks(item):
    """Flag historical meanings from definitions, never from example names."""
    profile = item["metadata"].get("ontology", item["metadata"])
    description = str(profile.get("description", ""))
    checks = {}
    if item["layer"] == "enterprise" and item["meaning"] == "Business Solution":
        assignments = profile.get("ec_assignments", [])
        if isinstance(assignments, str):
            assignments = json.loads(assignments, object_pairs_hook=unique_fields)
        if not isinstance(assignments, list) or any(not isinstance(row, dict) for row in assignments):
            raise ValueError("ec_assignments 结构无法核实")
        for index, row in enumerate(assignments):
            if "domain" in row:
                checks[f"domain[{index}]"] = f"核实 domain {row['domain']} 表示责任域还是使用场景"
        if "业务产品" in description and "技术服务" in description:
            checks["solution"] = "混合业务产品与技术服务，核实方案边界及各入边"
    if item["layer"] == "business" and item["meaning"] == "Product Line":
        if item["source_version"] is None and "平台服务目录" in description:
            return {"platform": "核实技术服务 BS 归属，保留原产品线与服务目录"}
    if item["layer"] == "enterprise" and item["meaning"] == "Technical Capability":
        if item["source_version"] is None:
            return {"technology": "核实技术准入与原有绑定，不从 TC 推断运行绑定"}
    return checks


def verify_decisions(item, checks, review):
    if not isinstance(review, dict) or review.get("sha256") != item["sha256"]:
        raise ValueError("缺少本版本逐项核实依据或摘要不符")
    checked(review.get("evidence"), r".*\S.*")
    version = item["source_version"] if item["source_version"] is not None else source_commit(review)
    decisions = review.get("decisions")
    if not isinstance(decisions, dict) or decisions.keys() != checks.keys():
        raise ValueError("核实清单与待核实项不一致")
    for value in decisions.values():
        checked(value, r".*\S.*")
    return version


def preview(roots, review=None, uncovered=()):
    report = migration_preview([])
    report.update(history=[], sources=[], impact={}, rollback={}, archive_rows=[],
                  snapshot=dict(libraries={}, files={}))
    mentions = defaultdict(set)
    covered = set()
    items = []
    for item in records(roots, report, covered, mentions):
        report["rollback"][item["path"]] = item["sha256"]
        if item["id"].startswith("ASSESSMENT-"):
            profile = item["metadata"].get("ontology", item["metadata"])
            report["history"].append(dict(locator=profile.get("locator"),
                                          evidence_digest=profile.get("evidence_digest"),
                                          id=item["id"], path=item["path"], sha256=item["sha256"],
                                          source_version=item["source_version"], snapshot=item["body"]))
        else:
            items.append(item)
    report["uncovered"] = sorted(set(uncovered) | (LAYERS - covered))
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
        item["relations"] = [*item["edges"], *_metadata_edges(item["metadata"], fields, origins)]
        for verb, target, section in item["relations"]:
            inbound[target].append(dict(consumer=item["id"], path=item["path"],
                                        relation=verb, section=section))
    targets = defaultdict(list)
    products = defaultdict(list)
    pending_reviews = dict(review or {})
    for item in items:
        key = item["id"]
        kind = key.rsplit("/", 1)[-1].partition("-")[0]
        if (kind in LEGACY_43 and item["source_version"] != "v2" and item["layer"] == LEGACY_43[kind][0]
                and item["meaning"] not in {"Stage", "阶段编号", "Step", "Task"}):
            try:
                rows = reviewed_targets(item, kind, pending_reviews.pop(key, None))
                blockers = []
            except ValueError as exc:
                rows, blockers = [], [dict(id=key, reason=str(exc))]
        else:
            row, blockers = propose(item, item["edges"], known)
            rows = [row] if row else []
        if not blockers and not rows and markdown.legacy_enterprise_path(
                item["relative"], key, item["layer"]):
            target = markdown.entity_relpath("business", key, bundle="enterprise")
            destination = item["docs"] / target
            if (destination.exists() or destination.resolve() != destination
                    or destination.is_symlink() or not destination.is_relative_to(item["docs"])):
                blockers.append(dict(id=key, reason=f"目标路径已占用或越界 {destination}"))
            rows = [dict(source=key, target=key, path=item["path"], layer=item["layer"],
                         target_path=target, target_layer=item["layer"],
                         meaning=item["meaning"], reason="企业业务按类型归档，身份保持不变")]
        profile = item["metadata"].get("ontology", item["metadata"])
        checks, decision = {}, None
        try:
            checks = semantic_checks(item)
            if checks:
                decision = pending_reviews.pop(key, None)
                item["source_version"] = verify_decisions(item, checks, decision)
        except ValueError as exc:
            blockers.append(dict(id=key, reason="；".join([*checks.values(), str(exc)])))
        if key not in known:
            blockers.append({"id": key, "reason": "重复主定义", "paths": origins[key]})
        source = {field: item[field] for field in ("id", "meaning", "layer", "path", "sha256", "source_version")}
        source.update(description=profile.get("description"), relations=item["relations"],
                      inbound=inbound[key], affected_paths=sorted(mentions[key] - {item["path"]}),
                      candidates=[r["target"] for r in rows], checks=checks, review=decision,
                      reason="；".join(b["reason"] for b in blockers)
                      or "；".join(r["reason"] for r in rows) or "保留原身份")
        report["sources"].append(source)
        report["blockers"].extend(dict(b, path=item["path"]) for b in blockers)
        if not rows and not blockers:
            report["unchanged"].append(key)
        for row in rows:
            row.setdefault("source_version", item["source_version"])
            row.update(sha256=item["sha256"], relations=item["relations"],
                       affected_paths=source["affected_paths"])
            row["references"] = sorted({ref["consumer"] for ref in inbound[key]})
            report["mappings"].append(row)
            if row["target"] != "未定":
                targets[row["target"]].append(row)
            if "system" in row:
                products[row["system"]].append(row)
        if rows or blockers:
            seen = {key}
            pending = [key]
            while pending:
                for edge in inbound[pending.pop()]:
                    consumer = edge["consumer"]
                    if consumer not in seen:
                        seen.add(consumer)
                        pending.append(consumer)
            report["impact"][key] = sorted(seen - {key})
        if (rows or blockers) and inbound[key]:
            report["affected_references"].append(dict(source=key, references=inbound[key]))
    for key in sorted(pending_reviews):
        report["blockers"].append(dict(id=key, paths=origins.get(key, []),
                                       reason="核实清单未消费，原身份或来源范围待核实"))
    for system, definitions in products.items():
        if len(definitions) > 1:
            for row in definitions:
                report["blockers"].append(dict(id=row["source"], path=row["path"],
                                               reason=f"{system} 对应多个产品"))
    for target, rows in targets.items():
        for row in rows:
            primary = row.get("primary")
            if primary and len(origins.get(primary, [])) + len(targets.get(primary, [])) != 1:
                report["blockers"].append(dict(id=row["source"], path=row["path"],
                                               reason=f"主要服务无法唯一定位 {primary}"))
            if len(rows) > 1 or (target != row["source"] and target in origins):
                report["blockers"].append(dict(id=row["source"], path=row["path"],
                                               reason=f"目标身份冲突 {target}"))
    return report


def verify_snapshot(roots, previous, review=None, uncovered=()):
    """Recompute from authorized roots only. Never follow paths supplied by the report."""
    if not isinstance(previous, dict) or not isinstance(previous.get("snapshot"), dict):
        raise ValueError("需要完整的迁移预览 JSON")
    before = previous["snapshot"].get("files")
    if not isinstance(before, dict) or not all(isinstance(v, dict) for v in before.values()):
        raise ValueError("快照文件清单无效")
    report = preview(roots, review, uncovered)
    after = report["snapshot"]["files"]
    changes = [
        dict(path=path, before=before.get(path, {}).get("sha256"),
             after=after.get(path, {}).get("sha256"))
        for path in sorted(before.keys() | after.keys()) if before.get(path) != after.get(path)
    ]
    # JSON normalizes tuples from the Markdown relation parser into arrays.
    if json.dumps(previous, sort_keys=True) != json.dumps(report, sort_keys=True):
        report["blockers"].append(dict(id="snapshot", reason="快照、覆盖范围或判断依据已变化，停止切换",
                                       paths=[change["path"] for change in changes]))
    report["changes"] = changes
    return report


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"核实清单重复键 {key}")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--review", type=Path, help="按原身份索引的核实清单 JSON")
    parser.add_argument("--uncovered", action="append", default=[], help="未授权或未覆盖逻辑库名，可重复")
    parser.add_argument("--verify-snapshot", type=Path, help="以先前完整预览 JSON 复核同一批次，变化返回 1")
    args = parser.parse_args()
    try:
        review = json.loads(args.review.read_text(), object_pairs_hook=unique_fields) if args.review else {}
        if not isinstance(review, dict):
            raise ValueError("核实清单必须是对象")
        if args.verify_snapshot:
            previous = json.loads(args.verify_snapshot.read_text(), object_pairs_hook=unique_fields)
            report = verify_snapshot(args.roots, previous, review, args.uncovered)
        else:
            report = preview(args.roots, review, args.uncovered)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return int(bool(report["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
