"""v2 系统控制声明校验。"""
import json


FIELDS = {"SYS": "authorization_scope", "SR": "rule_statements",
          "EVT": "handoff_conditions", "API": "entry_type"}


def _strings(item, *fields):
    for field in fields:
        if not isinstance(item, dict) or not isinstance(item.get(field), str) or not item[field].strip():
            raise ValueError(f"缺少 {field}")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"重复字段 {key}")
        result[key] = value
    return result


def validate_control(kind, metadata):
    field = FIELDS.get(kind)
    if kind == "API" or not field or field not in metadata:
        return
    _strings(metadata, field)
    data = json.loads(metadata[field], object_pairs_hook=_unique)
    if kind == "SYS":
        if not isinstance(data, list):
            raise ValueError("authorization_scope 需要授权列表")
        for grant in data:
            _strings(grant, "role", "function", "operation", "scope")
            if type(grant.get("forbid_self")) is not bool:
                raise ValueError("forbid_self 需要明确布尔值")
        return
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{field} 需要非空对象")
    if kind == "SR":
        _strings(data, "fr", "uc", "entry", "condition", "result", "exception")
        clauses = data.get("clauses")
        if not isinstance(clauses, dict) or any(not k.startswith("BR-") for k in clauses):
            raise ValueError("clauses 需要按 BR 列明条款")
        _strings(clauses, *clauses)
        if not clauses:
            _strings(data, "basis")
        if data["condition"] == "amount >= threshold" and (
                type(data.get("threshold")) is not int or data["threshold"] < 0):
            raise ValueError("threshold 需要非负整数")
    else:
        for event, link in data.items():
            _strings(link, "condition", "aggregation", "entry")
            objects = link.get("objects")
            if (not event.startswith("BE-") or not isinstance(objects, list) or not objects
                    or any(not isinstance(x, str) or not x.startswith("BO-") for x in objects)):
                raise ValueError("BE 需要明确 objects")
