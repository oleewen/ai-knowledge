"""Read effective BI contracts from the unique adjacent governance chain."""
import json
from pathlib import Path

from modules.knowledge.federation.links import config_values, load_parent
from modules.knowledge.federation._markdown import iter_v2_entities
from modules.knowledge.ontology.model.profile import SCHEMA_PATH, parse_ontology_profile
from modules.knowledge.ontology.query.business_solution import identity_inheritance, validate_identity_values

LAYERS = ("enterprise", "business", "system", "application")


def _chain(root):
    owner = next((p for p in (root, *root.parents) if (p / ".docsconfig").is_file()), None)
    if not owner:
        raise ValueError(f"缺少治理配置 {root}")
    layer = config_values(owner / ".docsconfig").get("KNOWLEDGE_TYPE")
    if layer == "meta" and root.parent == owner:
        layer = root.name
    if layer not in LAYERS:
        raise ValueError(f"未知治理层 {root}")
    if layer != "enterprise":
        parent = load_parent(root)
        if not parent or parent.knowledge_type != LAYERS[LAYERS.index(layer) - 1]:
            raise ValueError(f"{layer} 缺少相邻治理父库")
        yield from _chain(parent.local_doc_root())
    yield layer, root


def _declarations(root, contract):
    for path, meta, _ in iter_v2_entities(root):
        if meta.get("id") != contract and meta.get("identity_contract") != contract:
            continue
        parse_ontology_profile({"ontology": meta})
        if meta.get("id") == contract or "dimensions" in meta or "combination_constraints" in meta:
            yield path, meta


def _delta(meta, layer, dims):
    result = {}
    for key in ("dimensions", "combination_constraints"):
        raw = meta.get(key, "[]")
        rows = json.loads(raw) if isinstance(raw, str) else None
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"{layer} {key} 应为 JSON 对象数组")
        result[key] = rows
    allowed = json.loads(SCHEMA_PATH.read_text())["constraints"]["business_identity"]["value_source_kinds"]
    seen = set()
    for row in result["dimensions"]:
        name = row.get("id")
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError(f"{layer} {name} 维度标识缺失或重复")
        seen.add(name)
        if "lookup" in row:
            lookup = row["lookup"]
            if not isinstance(lookup, list) or len(lookup) != 2 or not all(
                isinstance(item, str) and item.strip() for item in lookup
            ):
                raise ValueError(f"{layer} {name} lookup 需要对象和属性")
        if "derive" in row:
            rule = row["derive"]
            if (not isinstance(rule, dict) or not isinstance(rule.get("field"), str)
                    or not rule["field"].strip() or not isinstance(rule.get("cases"), dict)
                    or not rule["cases"] or not all(isinstance(v, str) and v.strip()
                                                    for v in rule["cases"].values())):
                raise ValueError(f"{layer} {name} derive 需要字段与确定性取值表")
        prior = dims.get(name, {})
        if "semantics" in row and (not isinstance(row["semantics"], str) or not row["semantics"].strip()):
            raise ValueError(f"{layer} {name} 禁止清空维度语义")
        if "required" in row and not isinstance(row["required"], bool):
            raise ValueError(f"{layer} {name} 必选标记无效")
        if not prior and ("required" not in row or not row.get("semantics")):
            raise ValueError(f"{layer} {name} 缺少语义或必选标记")
        if not prior or "value_sources" in row or (row.get("required") and not prior.get("required")):
            kinds = row.get("value_sources")
            if not isinstance(kinds, list) or not kinds or any(k not in allowed for k in kinds):
                raise ValueError(f"{layer} {name} 缺少或不支持的取值来源")
            if prior and not set(kinds).issubset(prior["value_sources"]):
                raise ValueError(f"{layer} {name} 禁止扩大取值来源")
    return result


def query_identity(docs_dir, contract, *, values=None, sources=None):
    """Resolve one enterprise BI and its layer-local deltas without writing instances."""
    dims, rules, paths = {}, [], []
    for layer, root in _chain(Path(docs_dir).resolve()):
        rows = list(_declarations(root, contract))
        if not rows and layer != "enterprise":
            continue
        if len(rows) != 1:
            raise ValueError(f"{layer} {contract} 需要唯一声明，找到 {len(rows)}")
        path, meta = rows[0]
        if (layer == "enterprise") != (meta["hierarchy"] == "BI" and meta["id"] == contract):
            raise ValueError(f"{layer} {contract} 只能在企业首次定义")
        if layer == "enterprise":
            raw = meta.get("dimension_mapping", "{}")
            mappings = json.loads(raw) if isinstance(raw, str) else None
            if not isinstance(mappings, dict):
                raise ValueError(f"{contract} dimension_mapping 应为 JSON 对象")
        elif "dimension_mapping" in meta:
            raise ValueError("dimension_mapping 仅由企业 BI 声明")
        delta = _delta(meta, layer, dims)
        merged = identity_inheritance({"dimensions": list(dims.values()),
                                       "combination_constraints": rules}, delta)
        if merged["findings"]:
            raise ValueError("; ".join(f"{layer} {f['dimension']} {f['reason']}"
                                       for f in merged["findings"]))
        dims, rules = merged["dimensions"], merged["combination_constraints"]
        paths.append(str(path))
        for rule in rules:
            if set(rule) == {"when_values", "requires_values"}:
                if not all(isinstance(group, dict) and group and all(
                    name in dims and isinstance(value, str) and value.strip()
                    for name, value in group.items()
                ) for group in rule.values()):
                    raise ValueError(f"{layer} 组合约束无效 {rule}")
            elif set(rule) not in ({"if", "forbids"}, {"when", "requires"}) or not all(
                isinstance(name, str) and name in dims for name in rule.values()
            ):
                raise ValueError(f"{layer} 组合约束无效 {rule}")
    result = {"id": contract, "dimensions": dims, "combination_constraints": rules,
              "sources": paths, "status": "PASS"}
    if mappings:
        result["dimension_mapping"] = mappings
    if values is None:
        return result
    checked = validate_identity_values(result, values)
    sources = sources or {}
    missing_sources = sorted(values.keys() - sources.keys())
    for name, value in values.items():
        if name not in dims or not isinstance(value, str) or not value.strip():
            checked["errors"].append(f"{name} 未声明维度或无效值")
        elif name in sources and sources[name] not in dims[name]["value_sources"]:
            checked["errors"].append(f"{name} 取值来源不符")
    checked["missing_sources"] = missing_sources
    if checked["errors"]:
        checked["status"] = "FAIL"
    elif checked["missing"] or missing_sources:
        checked["status"] = "UNVERIFIED"
    checked["value_key"] = (contract, checked["value_key"]) if checked["status"] == "PASS" else None
    return {**result, **checked}


def validate_mapping(source, target, mapping):
    if not isinstance(mapping, dict):
        raise ValueError("维度映射应为 JSON 对象")
    seen = set()
    for src, dst in mapping.items():
        if src not in source["dimensions"] or not isinstance(dst, str) or dst not in target["dimensions"]:
            raise ValueError(f"未知映射维度 {src} → {dst}")
        if dst in seen:
            raise ValueError(f"{dst} 映射来源不唯一")
        seen.add(dst)
        if source["dimensions"][src]["semantics"] != target["dimensions"][dst]["semantics"]:
            raise ValueError(f"{src} → {dst} 语义不一致")


def validate_declaration(path, meta):
    """Run the same query for local BI definitions and explicit downstream deltas."""
    if meta.get("model_version") != "v2" or not {"dimensions", "combination_constraints", "dimension_mapping"} & meta.keys():
        return
    contract = meta["id"] if meta["hierarchy"] == "BI" else meta.get("identity_contract")
    if "dimension_mapping" in meta and meta["hierarchy"] != "BI":
        raise ValueError("dimension_mapping 仅由企业 BI 声明")
    if contract:
        root = next((p.parent for p in Path(path).parents if p.name == "knowledge"), None)
        if root is None:
            raise ValueError(f"{path} 缺少知识库根目录")
        target = query_identity(root, contract)
        if "dimension_mapping" in meta:
            for source_id, mapping in target.get("dimension_mapping", {}).items():
                validate_mapping(query_identity(root, source_id), target, mapping)
