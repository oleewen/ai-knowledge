"""只读主定义预览。输入为同一版本的声明集合，顺序和来源路径不参与判型。"""
import json
from pathlib import Path

from modules.knowledge.ontology.model.profile import _SEGMENT_RE, parse_ontology_profile

_SCHEMA = json.loads((Path(__file__).parents[1] / "schemas/definitions.json").read_text("utf-8"))
_TYPES = {kind: (layer, view) for layer, views in _SCHEMA["types"].items()
          for view, kinds in views.items() for kind in kinds}


def _index(rows):
    if not isinstance(rows, list):
        raise ValueError("主定义必须为数组")
    ownership = _SCHEMA["ownership"]
    hosts = ownership["hosts"]
    index = {}
    declarations = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() - {"type", "local_id", "host", "relations"}:
            raise ValueError("主定义包含未知字段或派生字段")
        kind, local = row["type"], row["local_id"]
        if kind not in _TYPES or not _SEGMENT_RE.fullmatch(local):
            raise ValueError("未知类型或非法局部 ID")
        host = row.get("host")
        if (kind in hosts) != ("host" in row) or ("host" in row and (not isinstance(host, str) or not host)):
            raise ValueError(f"{local} 宿主声明错误")
        key = f"{host}/{local}" if host and hosts[kind]["scope"] == "host" else local
        if key in index:
            raise ValueError(f"完整身份重复 {key}")
        layer, view = _TYPES[kind]
        path = _SCHEMA["path"].format(layer=layer, view=view, type=kind, id=key)
        index[key] = dict(type=kind, layer=layer, path=path, model_version=_SCHEMA["version"],
                          edges=[], incoming=[])
        declarations[key] = row
    for key, item in index.items():
        host = declarations[key].get("host")
        if host:
            if index.get(host, {}).get("type") != hosts[item["type"]]["target"]:
                raise ValueError(f"{key} 宿主不存在或类型错误")
            item["edges"].append((ownership["verb"], host))
        rules = _SCHEMA["relations"].get(item["type"], {})
        relations = declarations[key].get("relations", {})
        if not isinstance(relations, dict) or relations.keys() - rules.keys():
            raise ValueError(f"{key} 未声明的关系 {relations}")
        for verb, rule in rules.items():
            maximum = rule["max"]
            targets = relations.get(verb, [])
            if (not isinstance(targets, list) or len(targets) < rule["min"]
                    or (maximum is not None and len(targets) > maximum)
                    or len(set(targets)) != len(targets)):
                raise ValueError(f"{key} {verb} 基数错误或重复")
            for target in targets:
                if index.get(target, {}).get("type") != rule["target"]:
                    raise ValueError(f"{key} {verb} 完整引用失效或类型错误 {target}")
                target_owner = hosts.get(rule["target"], {}).get("target")
                if (host and target_owner == hosts[item["type"]]["target"]
                        and declarations[target]["host"] != host):
                    raise ValueError(f"{key} {verb} 跨宿主引用")
                item["edges"].append((verb, target))
    return index


def _check_moves(previous, current, moves):
    if not isinstance(moves, dict) or previous.keys() - current.keys() != moves.keys():
        raise ValueError("缺失身份必须逐项声明迁移，不能推断删除")
    if len(set(moves.values())) != len(moves) or set(moves.values()) - (current.keys() - previous.keys()):
        raise ValueError("迁移目标须为互不重复的新身份")
    for source, item in previous.items():
        updated = current[moves.get(source, source)]
        if updated["type"] != item["type"]:
            raise ValueError(f"{source} 身份类型冲突")
        for verb, target in item["edges"]:
            if (verb == _SCHEMA["ownership"]["verb"] and source not in moves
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
    allowed = {"model", "definitions", "previous", "moves", "retired", "visible"}
    if not isinstance(snapshot, dict) or snapshot.keys() - allowed:
        raise ValueError("主定义快照字段错误")
    if snapshot["model"] != _SCHEMA["version"]:
        raise ValueError("模型版本不兼容")
    index = _index(snapshot["definitions"])
    if index.keys() & _ids(snapshot, "retired", ()):
        raise ValueError("不能复用退役身份")
    _check_moves(_index(snapshot.get("previous", [])), index, snapshot.get("moves", {}))
    visible = _ids(snapshot, "visible", index)
    if visible - index.keys():
        raise ValueError("可见范围包含未知身份")
    for source in sorted(visible):
        edges = [edge for edge in index[source]["edges"] if edge[1] in visible]
        index[source]["edges"] = edges
        for verb, target in edges:
            index[target]["incoming"].append((verb, source))
    return {key: index[key] for key in visible}


def migrate_v2_store(text):
    """只提取旧系统存储的身份，不迁移业务属性或关系。"""
    profile = parse_ontology_profile(text)
    if profile.hierarchy != "DS":
        raise ValueError("仅支持旧系统 DS 身份迁移")
    return {"type": "DB", "local_id": profile.local_id}


def parse_snapshot(text):
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("主定义字段重复")
        return fields

    return preview(json.loads(text, object_pairs_hook=unique_fields))
