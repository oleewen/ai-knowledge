"""Read-only candidates over freshness checks. Each record may supply current
locations, dependencies (symbols), relations (entity IDs), view, new or conflict.
Edges point from consumer to provider. No inference of semantic equivalence.
"""
from collections import defaultdict, deque
import json
from pathlib import Path

from . import freshness
from .application import digest, git

VIEWS = {kind: view for view, kinds in (
    ("业务", "DE VO DMS"), ("产品", "FT UC SR"), ("应用", "API AS MS APP MODULE"),
    ("数据", "TBL PDS"), ("技术", "MW CMP")) for kind in kinds.split()}


def strings(row, key):
    values = row.get(key, [])
    if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError(f"{key} 需要字符串数组")
    return values


def changes(source, base):
    raw = git(source["root"], "--literal-pathspecs", "diff", "--no-ext-diff",
              "--find-renames", "--name-status", "-z", base, source["commit"],
              "--", source["scope"])
    fields = iter(raw.rstrip("\0").split("\0") if raw else [])
    moved, added = {}, set()
    for status in fields:
        path = next(fields)
        if status.startswith("R"):
            moved[path] = next(fields)
        elif status == "A":
            added.add(path)
    return moved, added


def resolve_locations(row, moved):
    if "locations" in row:
        return set(strings(row, "locations"))
    return {moved.get(path, path) for path in row["invalidation_scope"]}


def classify(check, files, moved):
    row = check["record"]
    old = set(row["invalidation_scope"])
    locations = resolve_locations(row, moved)
    for path in locations:
        if ".." in Path(path).parts or not Path(path).is_relative_to(row["scope"]):
            raise ValueError("定位越界")
    present = {p for p in locations if any(Path(f).is_relative_to(p) for f in files)}
    if row.get("conflict"):
        action = "冲突"
    elif check["affected"] is None or row["progress"] != "complete":
        action = "缺证"
    elif not present and check["affected"] and locations == old and not row.get("new"):
        action = "退役候选"
    elif not present or present != locations:
        action = "缺证"
    elif row.get("new"):
        action = "新增"
    elif old != locations:
        action = "定位调整"
    else:
        action = "修改" if check["affected"] else "无影响"
    return action, locations


def analyze(report):
    inventories = {}
    for source in report["sources"]:
        args = ["ls-tree", "-r", "--name-only", "-z", source["commit"]]
        inventories[freshness.key(source)] = freshness.paths(source["root"], args, source["scope"])
    sources = {freshness.key(s): s for s in report["sources"]}
    diffs = {}
    mapped = defaultdict(set)
    groups = defaultdict(list)
    symbols = defaultdict(set)
    for check in report["checks"]:
        row = check["record"]
        groups[row["entity"]].append(check)
        symbols[row["symbol"]].add(row["entity"])

    objects = {}
    consumers = defaultdict(set)
    for entity, checks in sorted(groups.items()):
        actions, locations, gaps, views = set(), set(), set(), set()
        declared = {}
        for check in checks:
            row = check["record"]
            kind = entity.split("/")[-1].split("-")[0]
            views.add(row.get("view", VIEWS.get(kind)))
            source = freshness.key(row)
            moved = {}
            if check["changed"]:
                key = source, row["commit"]
                if key not in diffs:
                    diffs[key] = changes(sources[source], row["commit"])
                moved, _ = diffs[key]
            action, paths = classify(check, inventories[source], moved)
            mapped[source].update(paths)
            if "locations" in row:
                identity = source, row["symbol"]
                if declared.setdefault(identity, paths) != paths:
                    actions.add("冲突")
            locations.update(paths)
            actions.add(action)
            for symbol in strings(row, "dependencies"):
                providers = symbols[symbol]
                if not providers:
                    gaps.add(symbol)
                for provider in providers:
                    consumers[provider].add(entity)
            for ref in strings(row, "relations"):
                if ref in groups:
                    consumers[ref].add(entity)
                else:
                    gaps.add(ref)
        if len(views) != 1 or not views <= set(VIEWS.values()):
            raise ValueError(f"需指定唯一视角 {entity}")
        if gaps:
            actions.add("缺证")
        if "退役候选" in actions and len(actions) > 1:
            actions.add("缺证")
        action = next(a for a in ("冲突", "缺证", "新增", "定位调整", "修改", "退役候选", "无影响")
                      if a in actions)
        impact = {"冲突": "待核实", "缺证": "待核实", "无影响": "无影响"}.get(action, "修改")
        objects[entity] = dict(entity=entity, view=views.pop(), action=action, impact=impact,
                               locations=sorted(locations), unresolved=sorted(gaps), via=[])
    report["unmapped"] = []
    for (key, base), (_, additions) in sorted(diffs.items()):
        for path in sorted(additions.intersection(inventories[key])):
            if not any(Path(path).is_relative_to(loc) for loc in mapped[key]):
                report["unmapped"].append(dict(repo=key[0], branch=key[1], scope=key[2],
                                               base=base, target=sources[key]["commit"],
                                               path=path, action="新增候选", impact="待核实"))
    return objects, consumers


def downstream(seeds, consumers):
    seen = set(seeds)
    pending = deque(sorted(seen))
    while pending:
        provider = pending.popleft()
        yield provider
        pending.extend(sorted(consumers[provider] - seen))
        seen.update(consumers[provider])


def preview(root, app, review_path, *, mode="incremental", targets=()):
    """Return full freshness evidence plus scoped objects. Token never authorizes writes."""
    if mode not in ("incremental", "targeted", "full", "readonly"):
        raise ValueError("未知分析模式")
    if (mode == "targeted") != bool(targets):
        raise ValueError("仅定向模式需要 --target")
    report = freshness.compare(root, app, review_path)
    objects, consumers = analyze(report)
    selected = set(targets)
    if selected - objects.keys():
        raise ValueError("定向实体未登记")
    report.update(mode=mode, targets=sorted(selected))
    manual = {review["scope"] for review in report["external_reviews"]}
    for key, item in objects.items():
        if mode == "full" or key in selected or key in manual:
            if item["impact"] == "无影响":
                item.update(action="仅验证", impact="仅验证")
    # Compute causes across the graph, then limit output to targets and consumers.
    active = {key for key, item in objects.items() if item["impact"] != "无影响"}
    for provider in downstream(active, consumers):
        for key in sorted(consumers[provider]):
            item = objects[key]
            if item["impact"] == "无影响":
                item.update(action="仅验证", impact="仅验证")
            item["via"].append(provider)
    selected = set(downstream(selected, consumers))
    report["objects"] = [item for key, item in objects.items()
                         if mode != "targeted" or key in selected]
    report["blocked"] = any(o["action"] == "冲突" for o in report["objects"])
    report["token"] = digest(json.dumps(report, sort_keys=True).encode())
    return report
