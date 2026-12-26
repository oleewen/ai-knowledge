"""Validated BR review periods. Calendar boundaries are inclusive."""
import json
from datetime import date


def calendar_day(value, field):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except (TypeError, ValueError):
        pass
    raise ValueError(f"{field} 必须为有效日期 YYYY-MM-DD")


def review_periods(raw):
    rows = json.loads(raw) if isinstance(raw, str) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("rule_statements 必须为非空 JSON 数组")
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("复核条款必须为对象")
        start = calendar_day(row.get("effective_from"), "effective_from")
        if "effective_to" in row and calendar_day(row["effective_to"], "effective_to") < start:
            raise ValueError("effective_to 早于生效日")
        if type(row.get("threshold")) is not int or row["threshold"] < 0:
            raise ValueError("threshold 必须为非负整数元")
        if not isinstance(row.get("approved", True), bool):
            raise ValueError("approved 必须为布尔值")
        if not isinstance(row.get("applicable_scope"), dict):
            raise ValueError("applicable_scope 必须为对象")
        exceptions = row.get("exceptions", [])
        if not isinstance(exceptions, list):
            raise ValueError("exceptions 必须为数组")
        for item in exceptions:
            if (not isinstance(item, dict) or type(item.get("approved")) is not bool
                    or not isinstance(item.get("applicable_scope"), dict)
                    or not isinstance(item.get("basis"), str) or not item["basis"].strip()):
                raise ValueError("例外需要批准状态、范围和依据")
            if calendar_day(item.get("effective_to"), "effective_to") < calendar_day(
                    item.get("effective_from"), "effective_from"):
                raise ValueError("例外失效日早于生效日")
    return rows
