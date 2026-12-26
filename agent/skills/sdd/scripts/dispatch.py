"""Read-only batch proposal. Ownership and claims stay with SDD."""
import json
import sys


def string_keys(value):
    return isinstance(value, list) and all(
        isinstance(key, str) and key and key == key.strip() for key in value
    )


def propose(data):
    if not isinstance(data, dict):
        return dict(batch=[], error="调度输入必须为对象")
    unknown = data.keys() - {"ready", "active", "candidates", "serial_safe"}
    if unknown:
        return dict(batch=[], error=f"未知字段 {sorted(unknown)}")
    ready = data.get("ready")
    active = data.get("active")
    tasks = data.get("candidates")
    if not string_keys(ready) or len(set(ready)) != len(ready):
        return dict(batch=[], error="ready 必须为无重复的编号数组")
    if not string_keys(active):
        return dict(batch=[], error="active 必须为资源键数组")
    if not isinstance(tasks, dict):
        return dict(batch=[], error="candidates 必须为对象")
    if not isinstance(data.get("serial_safe", False), bool):
        return dict(batch=[], error="serial_safe 必须为布尔值")
    for key in ready:
        if key not in tasks:
            return dict(batch=[], error=f"缺少 candidates.{key}")
    for key, resources in tasks.items():
        if not string_keys([key]) or (resources is not None and
                                     (not resources or not string_keys(resources))):
            return dict(batch=[], error=f"candidates.{key} 需要有效票号及非空资源键数组或 null")
    busy = set(active)
    if any(tasks[key] is None for key in ready):
        if data.get("serial_safe") is not True:
            return dict(batch=[], error="candidates 含 null，须确认独占并设置 serial_safe")
        return dict(batch=[] if busy else ready[:1])
    batch = []
    for key in ready:
        resources = tasks[key]
        if busy.isdisjoint(resources):
            busy.update(resources)
            batch.append(key)
    return dict(batch=batch)


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"重复字段或票号 {key}")
        fields[key] = value
    return fields


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    except ValueError as exc:
        result = dict(batch=[], error=f"调度输入必须为有效 JSON，{exc}")
    else:
        result = propose(data)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(int("error" in result))
