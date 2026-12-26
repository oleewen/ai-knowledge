"""Read-only batch proposal. Ownership and claims stay with SDD."""
import json
import sys

REQUIRED = ("implement-spec", "implement", "tdd", "code-review")


def propose(data):
    available = data.get("available") if isinstance(data, dict) else None
    if not isinstance(available, list) or not all(isinstance(item, str) for item in available):
        return dict(batch=[], error="available 必须为字符串数组")
    missing = [name for name in REQUIRED if name not in available]
    if missing:
        return dict(batch=[], missing=missing, error="请用 agent-install 预览并安装编排组合")
    ready = data["ready"]
    tasks = data["candidates"]
    busy = set(data["active"])
    if any(not tasks.get(key) for key in ready):
        if data.get("serial_safe") is not True:
            return dict(batch=[], error="隔离不足且没有安全串行工作区")
        return dict(batch=[] if busy else ready[:1])
    batch = []
    for key in ready:
        resources = tasks[key]
        if busy.isdisjoint(resources):
            busy.update(resources)
            batch.append(key)
    return dict(batch=batch)


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
    except ValueError:
        result = dict(batch=[], error="调度输入必须为有效 JSON")
    else:
        result = propose(data)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(int("error" in result))
