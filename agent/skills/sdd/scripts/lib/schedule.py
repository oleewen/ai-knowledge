"""只读排程与剩余关键路径。"""
import json
import re
import sys
from graphlib import TopologicalSorter

from .stage_evidence import unique_fields


def priorities(graph):
    """按逆拓扑顺序计算含本票的剩余最长链。"""
    lengths = dict.fromkeys(graph, 1)
    for key in reversed(list(TopologicalSorter(graph).static_order())):
        for parent in graph[key]:
            lengths[parent] = max(lengths[parent], lengths[key] + 1)
    return lambda key: (-lengths[key], key)


def schedule(graph, limit):
    """Unit rounds only. Keep at most 32 witnesses for tied longest paths."""
    priority = priorities(graph)
    remaining = dict(graph)
    rounds, depth, paths = [], {}, {}
    while remaining:
        ready = sorted((k for k, deps in remaining.items() if depth.keys() >= set(deps)),
                       key=priority)
        if not ready:
            raise ValueError("依赖成环或引用缺失")
        batch = ready[:limit]
        rounds.append(batch)
        for key in batch:
            deps = remaining.pop(key)
            longest = max((depth[d] for d in deps), default=0)
            depth[key] = longest + 1
            paths[key] = ([[key]] if not deps else
                          [path + [key] for d in deps if depth[d] == longest
                           for path in paths[d]][:32])
    maximum = max(depth.values())
    chains = [path for k in depth if depth[k] == maximum for path in paths[k]]
    return dict(blocked_by=graph, rounds=rounds, depth=maximum,
                critical_paths=chains[:32], minutes=None)


def analyze(limit):
    data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or not isinstance(data.get("tickets"), list):
        raise ValueError("需要 tickets 数组")
    graph = {ticket["id"]: ticket["blocked_by"] for ticket in data["tickets"]}
    if limit < 1 or not graph or len(graph) != len(data["tickets"]):
        raise ValueError("需要正并发上限和非空、不重复的工单")
    for key, deps in graph.items():
        if (not re.fullmatch("[0-9]+", key) or not isinstance(deps, list)
                or any(d not in graph for d in deps) or len(set(deps)) != len(deps)):
            raise ValueError("需要数字编号和有效的 blocked_by 列表")
    original = schedule(graph, limit)
    proposed = dict(graph)
    kinds = {k: dict.fromkeys(deps, "hard") for k, deps in graph.items()}
    suggestions = data.get("suggestions", [])
    if not isinstance(suggestions, list):
        raise ValueError("建议须为数组")
    for item in suggestions:
        key = item["id"]
        prep = "prepare-" + key
        changes = item["dependencies"]
        if (key not in graph or prep in proposed or not isinstance(changes, dict)
                or not changes or not changes.keys() <= kinds[key].keys()
                or not set(changes.values()) <= {"interface", "integration", "hard"}
                or set(changes.values()) == {"hard"}):
            raise ValueError("建议须针对原有依赖，且至少含一条接口或联验依赖")
        for field in ("reason", "inputs", "preparation", "verification"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"建议缺少 {field}")
        kinds[key].update(changes)
        proposed[prep] = [d for d in graph[key] if kinds[key][d] == "hard"]
        proposed[key] = graph[key] + [prep]
    return dict(advisory_only=True, limit=limit, original=original,
                proposed=schedule(proposed, limit), dependencies=kinds,
                suggestions=suggestions)


def command(args):
    try:
        return dict(ok=True, **analyze(args.limit))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"排程输入无效 {exc}") from exc
