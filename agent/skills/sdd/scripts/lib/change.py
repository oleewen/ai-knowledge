"""同一 Feature 内的增量修订。占用和状态迁移沿用 ownership。"""
from graphlib import TopologicalSorter

from .tickets import inspect_feature


def plan(feature, roots, decisions=None):
    """先列暂停范围，再按人工核实的结论分流已有结果。"""
    graph = inspect_feature(feature)
    if not graph["ok"]:
        raise ValueError(graph["errors"])
    deps = graph["dependencies"]
    affected = set(roots)
    if not affected or not affected <= deps.keys():
        raise ValueError("缺少变更票或票号越界")
    pause = []
    for key in TopologicalSorter(deps).static_order():
        if key in affected or affected.intersection(deps[key]):
            affected.add(key)
            pause.append(key)
    states = graph["statuses"]
    active = [k for k in pause if states[k] in ("claimed", "implemented")]
    review = [k for k in pause if states[k] in ("implemented", "resolved")]
    result = dict(pause=pause, release=active, review=review)
    if decisions is None:
        return result
    if decisions.keys() != set(review):
        raise ValueError("须逐票评估已有结果")
    groups = {"rework": [], "reverify": [], "unaffected": []}
    for key in review:
        action, reason = decisions[key]
        if action not in groups or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{key} 缺少影响判断或理由")
        groups[action].append(key)
    return dict(result, reopen=[k for k in groups["rework"] if states[k] == "resolved"],
                **groups)
