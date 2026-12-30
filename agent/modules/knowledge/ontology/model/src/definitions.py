"""只读主定义预览。输入为同一版本的声明集合，顺序和来源路径不参与判型。"""
import json
from pathlib import Path

from modules.knowledge.ontology.model.profile import _SEGMENT_RE, parse_ontology_profile
from modules.knowledge.ontology.model.src.business import (
    derive_consumptions, derive_domains, derive_integrations, derive_positions, derive_transitions,
    derive_usage, validate_business,
)
from modules.knowledge.ontology.model.src.delivery import derive_delivery, validate_delivery
from modules.knowledge.ontology.model.src.identity import derive_decisions
from modules.knowledge.ontology.model.src.product import derive_products, validate_products
from modules.knowledge.ontology.model.src.quality import derive_quality, validate_quality

_SCHEMAS = Path(__file__).parents[1] / "schemas"
_MODEL_FILES = {"definitions-1": "definitions.json", "definitions-2": "definitions-2.json"}


def _schema(version):
    if version not in _MODEL_FILES:
        raise ValueError("模型版本不兼容")
    schema = json.loads((_SCHEMAS / _MODEL_FILES[version]).read_text("utf-8"))
    if schema["version"] != version:
        raise ValueError("模型版本不兼容")
    return schema


def _references(schema, key, verb, targets, rule, rows, edges):
    if rule.get("scalar"):
        targets = [targets]
    maximum = rule.get("max")
    if (not isinstance(targets, list) or len(targets) < rule.get("min", 0)
            or (maximum is not None and len(targets) > maximum)
            or len(set(targets)) != len(targets)):
        raise ValueError(f"{key} {verb} 基数错误或重复")
    hosts = schema["ownership"]["hosts"]
    host = rows[key].get("host")
    for target in targets:
        if not isinstance(target, str):
            raise ValueError(f"{key} {verb} 引用格式错误")
        if "fragment" in rule:
            target, _, local = target.rpartition(rule.get("separator", "/"))
            attrs = rows.get(target, {}).get("attributes", {})
            records = attrs.get(rule["fragment"], []) if isinstance(attrs, dict) else []
            if not any(record["local_id"] == local for record in records):
                raise ValueError(f"{key} {verb} 内嵌引用失效")
        if rows.get(target, {}).get("type") != rule["target"]:
            raise ValueError(f"{key} {verb} 完整引用失效或类型错误 {target}")
        target_owner = hosts.get(rule["target"], {}).get("target")
        if (host and target_owner == hosts[rows[key]["type"]]["target"]
                and rows[target].get("host") != host and not rule.get("cross_host")):
            raise ValueError(f"{key} {verb} 跨宿主引用")
        edges.append((verb, target))


def _attributes(schema, key, values, rules, rows, edges):
    if not isinstance(values, dict) or values.keys() - rules.keys():
        raise ValueError(f"{key} 属性未声明或格式错误")
    for name, rule in rules.items():
        if name not in values and not rule.get("required"):
            continue
        value = values.get(name)
        if "target" in rule:
            _references(schema, key, rule.get("verb", name), value, rule, rows, edges)
        elif "items" in rule:
            if not isinstance(value, list):
                raise ValueError(f"{key} {name} 必须为数组")
            seen = set()
            for record in value:
                _attributes(schema, key, record, schema["records"][rule["items"]], rows, edges)
                if "local_id" in record:
                    local = record["local_id"]
                    if not _SEGMENT_RE.fullmatch(local) or local in seen:
                        raise ValueError(f"{key} {name} 局部标识非法或重复")
                    seen.add(local)
        elif rule.get("type") == "strings":
            if (not isinstance(value, list) or len(value) < rule.get("min", 0)
                    or not all(isinstance(v, str) and v and v == v.strip() for v in value)
                    or len(set(value)) != len(value)):
                raise ValueError(f"{key} {name} 文本数组错误")
        elif rule.get("type") == "object":
            if not isinstance(value, dict):
                raise ValueError(f"{key} {name} 必须为对象")
        elif "enum" in rule:
            if not any(type(value) is type(v) and value == v for v in rule["enum"]):
                raise ValueError(f"{key} {name} 枚举错误")
        elif not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError(f"{key} {name} 必须为非空文本")


def _has_facts(row, types):
    if not isinstance(row, dict):
        return False
    layer = types.get(row.get("type"), (None,))[0]
    return "attributes" in row or (
        layer in ("enterprise", "business") and ("host" in row or row.get("relations", {}) != {})
    )


def _index(schema, rows, full=False):
    if not isinstance(rows, list):
        raise ValueError("主定义必须为数组")
    types = {kind: (layer, view) for layer, views in schema["types"].items()
             for view, kinds in views.items() for kind in kinds}
    full = full or any(_has_facts(row, types) for row in rows)
    ownership = schema["ownership"]
    hosts = ownership["hosts"]
    index = {}
    declarations = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() - {"type", "local_id", "host", "relations", "attributes"}:
            raise ValueError("主定义包含未知字段或派生字段")
        kind, local = row["type"], row["local_id"]
        if kind not in types or not _SEGMENT_RE.fullmatch(local):
            raise ValueError("未知类型或非法局部 ID")
        host = row.get("host")
        rule = hosts.get(kind, {})
        # 身份预览保留 03 的 MS、AS、API 和全局 AC 宿主要求。
        required = rule.get("min", 1) if full else (rule.get("scope") == "host" or kind == "AC")
        if "host" in row:
            if not rule or not isinstance(host, str) or not host:
                raise ValueError(f"{local} 宿主声明错误")
        elif rule and required:
            raise ValueError(f"{local} 缺少宿主")
        key = f"{host}/{local}" if host and hosts[kind]["scope"] == "host" else local
        if key in index:
            raise ValueError(f"完整身份重复 {key}")
        layer, view = types[kind]
        path = schema["path"].format(layer=layer, view=view, type=kind, id=key)
        index[key] = dict(type=kind, layer=layer, path=path, model_version=schema["version"],
                          edges=[], incoming=[])
        declarations[key] = row
    for key, item in index.items():
        host = declarations[key].get("host")
        if host:
            if index.get(host, {}).get("type") != hosts[item["type"]]["target"]:
                raise ValueError(f"{key} 宿主不存在或类型错误")
            item["edges"].append((ownership["verb"], host))
        if not full and item["layer"] in ("enterprise", "business"):
            continue
        rules = schema["relations"].get(item["type"], {})
        relations = declarations[key].get("relations", {})
        if not isinstance(relations, dict) or relations.keys() - rules.keys():
            raise ValueError(f"{key} 未声明的关系 {relations}")
        for verb, rule in rules.items():
            # 03 的身份预览只要求 DE 声明 parent。完整快照执行全部基数。
            if not full and item["type"] != "DE" and relations.get(verb, []) == []:
                continue
            _references(schema, key, verb, relations.get(verb, []), rule, declarations, item["edges"])
        if full:
            _attributes(schema, key, declarations[key].get("attributes", {}),
                        schema["attributes"].get(item["type"], {}), declarations, item["edges"])
    if full:
        validate_business(declarations, index, schema["version"])
        if schema["version"] == "definitions-2":
            validate_quality(declarations)
            validate_products(declarations, index)
        validate_delivery(declarations, index)
        for item in index.values():
            item["edges"] = list(dict.fromkeys(item["edges"]))
    return index, full


def _check_moves(schema, previous, current, moves):
    if not isinstance(moves, dict) or previous.keys() - current.keys() != moves.keys():
        raise ValueError("缺失身份必须逐项声明迁移，不能推断删除")
    if len(set(moves.values())) != len(moves) or set(moves.values()) - (current.keys() - previous.keys()):
        raise ValueError("迁移目标须为互不重复的新身份")
    for source, item in previous.items():
        updated = current[moves.get(source, source)]
        if updated["type"] != item["type"]:
            raise ValueError(f"{source} 身份类型冲突")
        for verb, target in item["edges"]:
            if (verb == schema["ownership"]["verb"] and source not in moves
                    and target not in moves and (verb, target) not in updated["edges"]):
                raise ValueError("宿主变更必须声明身份迁移")
            if target in moves and (verb, moves[target]) not in updated["edges"]:
                raise ValueError(f"{source} {verb} 未同步引用 {target}")


def _ids(snapshot, field, default):
    if field not in snapshot:
        return set(default)
    values = snapshot[field]
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise ValueError(f"{field} 必须为完整身份数组")
    return set(values)


def preview(snapshot):
    """按完整快照检查引用。previous 和 retired 由调用方从已核实历史提供。"""
    try:
        return _preview(snapshot)
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(snapshot, dict) and "visible" in snapshot:
            raise ValueError("受限范围内主定义或迁移引用校验失败") from None
        raise ValueError(str(exc)) from exc


def _preview(snapshot):
    allowed = {"model", "definitions", "previous", "moves", "retired", "visible", "validation"}
    if not isinstance(snapshot, dict) or snapshot.keys() - allowed:
        raise ValueError("主定义快照字段错误")
    schema = _schema(snapshot["model"])
    if "validation" in snapshot and snapshot["validation"] != "full":
        raise ValueError("未知 validation")
    rows = snapshot["definitions"]
    index, full = _index(schema, rows, "validation" in snapshot)
    if index.keys() & _ids(snapshot, "retired", ()):
        raise ValueError("不能复用退役身份")
    previous, _ = _index(schema, snapshot.get("previous", []))
    _check_moves(schema, previous, index, snapshot.get("moves", {}))
    visible = _ids(snapshot, "visible", index)
    if visible - index.keys():
        raise ValueError("可见范围包含未知身份")
    for source in sorted(visible):
        edges = [edge for edge in index[source]["edges"] if edge[1] in visible]
        index[source]["edges"] = edges
    result = {key: index[key] for key in visible}
    if full:
        if schema["version"] == "definitions-2":
            derive_domains(result, schema["ownership"]["verb"])
            derive_positions(result, rows)
            derive_integrations(result, rows)
            derive_decisions(result, previous)
            derive_consumptions(result, rows)
            derive_transitions(result, rows)
            derive_quality(result, rows)
            derive_products(result, rows)
        derive_delivery(result, rows)
    for source in sorted(visible):
        for verb, target in index[source]["edges"]:
            index[target]["incoming"].append((verb, source))
    derive_usage(result, schema["ownership"]["verb"])
    return result


def migrate_v2_store(text):
    """只提取旧系统存储的身份，不迁移业务属性或关系。"""
    profile = parse_ontology_profile(text)
    if profile.hierarchy != "DS":
        raise ValueError("仅支持旧系统 DS 身份迁移")
    return {"type": "DB", "local_id": profile.local_id}


def decode_snapshot(text):
    """保留版本与校验模式，拒绝任意层级的重复字段。"""
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("主定义字段重复")
        return fields

    return json.loads(text, object_pairs_hook=unique_fields)


def parse_snapshot(text):
    return preview(decode_snapshot(text))
