"""Explicit BI mappings across independently resolved governance chains."""
from pathlib import Path

from modules.knowledge.federation.identity_contract import query_identity, validate_mapping
from modules.knowledge.instance.document.markdown import iter_bundle_markdown_files
from modules.knowledge.ontology.model import frontmatter


def handoff_consumers(enterprise_root, source_id, dimension):
    """Find affected target contracts within the specified enterprise library."""
    source = query_identity(enterprise_root, source_id)
    consumers = {}
    for path in iter_bundle_markdown_files(Path(enterprise_root) / "knowledge"):
        match = frontmatter.FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
        meta = frontmatter.parse(match[1]).get("ontology") if match else None
        if not isinstance(meta, dict) or meta.get("model_version") != "v2":
            continue
        if meta.get("hierarchy") != "BI" or "dimension_mapping" not in meta:
            continue
        target = query_identity(enterprise_root, meta["id"])
        mapping = target.get("dimension_mapping", {}).get(source_id, {})
        validate_mapping(source, target, mapping)
        if dimension in mapping:
            consumers[target["id"]] = mapping[dimension]
    return consumers


def query_handoff(source_root, source_id, target_root, target_id, *, values, sources,
                  objects=None, explicit=None, context=None, facts=None):
    source = query_identity(source_root, source_id, values=values, sources=sources)
    if source["status"] != "PASS":
        raise ValueError(f"来源身份无效 {source_id} {source}")
    target = query_identity(target_root, target_id)
    mappings = target.get("dimension_mapping", {})
    if source_id not in mappings:
        raise ValueError(f"{target_id} 缺少来自 {source_id} 的显式映射")
    mapping = mappings[source_id]
    validate_mapping(source, target, mapping)
    mapped = {dst: src for src, dst in mapping.items() if src in values}
    resolved = {dst: values[src] for dst, src in mapped.items()}
    origins = dict.fromkeys(mapped, "handoff_context")
    errors = []

    def supply(name, value, kind):
        if name in resolved:
            if resolved[name] != value or origins[name] != kind:
                errors.append(f"{name} 取值或来源冲突")
            return
        resolved[name], origins[name] = value, kind

    for kind, inputs in (("explicit", explicit), ("handoff_context", context)):
        for name, value in (inputs or {}).items():
            supply(name, value, kind)
    for name, dim in target["dimensions"].items():
        if "business_object_lookup" in dim["value_sources"] and dim.get("lookup"):
            entity, field = dim["lookup"]
            record = (objects or {}).get(entity, {})
            if field in record:
                supply(name, record[field], "business_object_lookup")
        if "deterministic_rule" in dim["value_sources"] and dim.get("derive"):
            rule = dim["derive"]
            fact = (facts or {}).get(rule["field"])
            if isinstance(fact, str) and fact in rule["cases"]:
                supply(name, rule["cases"][fact], "deterministic_rule")
    result = query_identity(target_root, target_id, values=resolved, sources=origins)
    if errors:
        result.update(status="FAIL", errors=result["errors"] + errors, value_key=None)
    return {**result, "values": resolved, "mapped_from": mapped, "value_sources": origins,
            "input_obligation_changed": False,
            "retained_context": {k: v for k, v in values.items() if k not in mapping}}
