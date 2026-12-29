"""Product portfolio and reverse supply lookup across selected v2 libraries."""
import json
from modules.knowledge.federation import relations

from modules.knowledge.ontology.query.business_solution import product_supply_view
from modules.knowledge.federation.links import config_values
from modules.knowledge.federation._markdown import iter_v2_entities, prose_only
from modules.knowledge.ontology.model.src.loader import default_schema_data
from modules.knowledge.ontology.model.edge_rules import technology_findings
from modules.knowledge.ontology.model.platform_supply import POLICY_FIELDS, SERVICE_FIELDS
from modules.knowledge.ontology.model.profile import parse_ontology_profile


def _records(roots):
    records = {}
    schema = default_schema_data()
    for root in roots:
        layer = config_values(root.parent / ".docsconfig").get("KNOWLEDGE_TYPE")
        for path, row, body in iter_v2_entities(root):
            if row.get("hierarchy") not in {"BS", "APP", "PL", "DC", "TC", "MW", "CMP"}:
                continue
            edges, _ = relations.parse(body, prose_only)
            if row["hierarchy"] == "PL":
                owners = [key for verb, key, _ in edges if verb == "parent"]
                if len(owners) != 1 or not owners[0].startswith("BS-"):
                    raise ValueError(f"{path} PL 必须唯一归属 BS")
                row["main_definition_bs"] = owners[0]
            profile = parse_ontology_profile({"ontology": row})
            if profile.layer_scope != layer:
                raise ValueError(f"{path} 应位于 {profile.layer_scope}")
            if profile.id in records:
                raise ValueError(f"{path} {profile.id} 多个主定义")
            if profile.hierarchy in ("MW", "CMP"):
                links = [key for verb, key, _ in edges if verb == "implements_to"]
                apps = [key for key in links if key.startswith("APP-")]
                if len(apps) > 1:
                    raise ValueError(f"{path} 运行绑定只能归属一个 APP")
                row["app_ref"] = next(iter(apps), None)
                row["middleware_refs"] = [key for key in links if key.startswith("MW-")]
                row["capability_refs"] = sorted(set(row.get("capability_refs", [])) |
                                                {key for key in links if key.startswith("TC-")})
                findings = technology_findings(dict(row, perspective="technical"), body, schema)
                if any(status == "FAIL" for status, _, _ in findings):
                    raise ValueError(f"{path} 运行绑定或凭据不安全")
                row["runtime"] = next((status for status, rule, _ in findings
                                       if rule == "technology.runtime_evidence"), "UNVERIFIED")
            records[profile.id] = row
    return records


def query_supply(roots, target):
    """Resolve a product or reverse lookup within the supplied docs roots."""
    records = _records(roots)
    row = records[target]
    products = {k: v for k, v in records.items() if v["hierarchy"] == "PL"}
    applications = {k: v for k, v in records.items() if v["hierarchy"] in ("MW", "CMP")}
    capabilities = row.get("capability_refs", []) if target in products else []

    def service_exists(ref):
        host, _, local = ref.partition("#")
        return local in products.get(host, {}).get("service_catalog", [])

    def adoption(item):
        hosts = {ref.partition("#")[0] for ref in item.get("platform_service_refs", [])
                 if service_exists(ref)}
        return sorted(hosts.union(item.get("product_refs", []), item.get("capability_refs", [])))

    def resolved(key):
        return key in records and records[key]["hierarchy"] == key.partition("-")[0]

    owner = row.get("main_definition_bs") if target in products else None
    consumes = row.get("consumer_refs", []) if target in products else []
    adopts = adoption(row) if target in applications else []
    refs = capabilities + consumes + adopts + ([owner] if owner else [])
    app = row.get("app_ref")
    middleware = row.get("middleware_refs", [])
    refs += middleware + ([app] if app else [])
    services = []
    for ref in row.get("platform_service_refs", []):
        if service_exists(ref):
            services.append(ref)
        else:
            refs.append(ref)
    return {
        "app": app if resolved(app) else None,
        "middleware": sorted(key for key in middleware if resolved(key)),
        "services": sorted(services),
        "runtime": row.get("runtime"),
        "supply": product_supply_view(row, evidence=json.loads(row.get("evidence_refs", "[]")))
                  if target in products else None,
        "policy": {key: row[key] for key in POLICY_FIELDS if key in row and row["hierarchy"] == "TC"},
        "service": {key: row[key] for key in SERVICE_FIELDS if key in row and target in products},
        "unresolved": sorted({key for key in refs if not resolved(key)}),
        "adopts": sorted(key for key in adopts if resolved(key)),
        "adopters": sorted(k for k, v in applications.items() if target in adoption(v)),
        "owner": owner if resolved(owner) else None,
        "products": sorted(k for k, v in products.items() if v.get("main_definition_bs") == target),
        "supports": sorted(c for c in capabilities if resolved(c) and c.startswith("DC-")),
        "provides": sorted(c for c in capabilities if resolved(c) and c.startswith("TC-")),
        "consumes": sorted(key for key in consumes if resolved(key)),
        "providers": sorted(k for k, v in products.items()
                            if row["hierarchy"] == "TC" and target in v.get("capability_refs", [])),
        "supporters": sorted(k for k, v in products.items()
                             if row["hierarchy"] == "DC" and target in v.get("capability_refs", [])),
        "consumers": sorted(k for k, v in products.items() if target in v.get("consumer_refs", [])),
    }


def migrate_platform(old, line_id):
    """Project only confirmed legacy supply fields, leaving product identity untouched."""
    from modules.knowledge.ontology.model.platform_supply import validate, _reference

    owner = old.get("main_definition_bs")
    if (old.get("hierarchy") != "PD" or not _reference(old.get("id"), {"PD"})
            or not _reference(line_id, {"PL"}) or not _reference(owner, {"BS"})
            or not old.get("service_catalog") or not old.get("supply_mode")):
        raise ValueError("迁移须核实旧 PD、目标 PL、所属 BS、供给方式和服务条目")
    fields = {key: old[key] for key in (*SERVICE_FIELDS, "supply_mode", "provider",
                                       "capability_refs", "evidence_refs") if key in old}
    validate(dict(fields, hierarchy="PL"), default_schema_data()["constraints"]["platform_supply"])
    return {"id": line_id, "hierarchy": "PL", "parent": owner, "fields": fields,
            "services": [f"{line_id}#{local}" for local in fields["service_catalog"]]}
