"""Product portfolio and reverse supply lookup across selected v2 libraries."""
import json

from modules.knowledge.ontology.query.business_solution import product_supply_view
from modules.knowledge.federation.links import config_values
from modules.knowledge.instance.document.markdown import iter_bundle_markdown_files
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.platform_supply import SERVICE_FIELDS
from modules.knowledge.ontology.model.profile import parse_ontology_profile


def _records(roots):
    records = {}
    for root in roots:
        layer = config_values(root.parent / ".docsconfig").get("KNOWLEDGE_TYPE")
        for path in iter_bundle_markdown_files(root / "knowledge"):
            match = frontmatter.FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
            if not match:
                continue
            row = frontmatter.parse(match[1]).get("ontology")
            if not isinstance(row, dict) or row.get("model_version") != "v2":
                continue
            if row.get("hierarchy") not in {"BS", "PD", "DC", "TC", "MW", "CMP"}:
                continue
            profile = parse_ontology_profile({"ontology": row})
            if profile.layer_scope != layer:
                raise ValueError(f"{path} 应位于 {profile.layer_scope}")
            if profile.id in records:
                raise ValueError(f"{path} {profile.id} 多个主定义")
            records[profile.id] = row
    return records


def query_supply(roots, target):
    """Resolve a product or reverse lookup within the supplied docs roots."""
    records = _records(roots)
    row = records[target]
    products = {k: v for k, v in records.items() if v["hierarchy"] == "PD"}
    applications = {k: v for k, v in records.items() if v["hierarchy"] in ("MW", "CMP")}
    capabilities = row.get("capability_refs", []) if target in products else []

    def adoption(item):
        return item.get("product_refs", []) + item.get("capability_refs", [])

    def resolved(key):
        return key in records and records[key]["hierarchy"] == key.partition("-")[0]

    owner = row.get("main_definition_bs") if target in products else None
    consumes = row.get("consumer_refs", []) if target in products else []
    adopts = adoption(row) if target in applications else []
    refs = capabilities + consumes + adopts + ([owner] if owner else [])
    return {
        "supply": product_supply_view(row, evidence=json.loads(row.get("evidence_refs", "[]")))
                  if target in products else None,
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
