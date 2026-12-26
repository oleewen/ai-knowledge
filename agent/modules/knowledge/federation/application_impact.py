"""应用影响只读查询，范围限于调用方提供的联邦库与证据。"""


def query_field_impact(lineage, attribute, *, history=None, unknown_value=None):
    """按 ENT.属性组筛选 query_lineage 结果。读写证据粒度为结构，权限粒度为 ENT。"""
    entity, _, group = attribute.partition(".")
    model = lineage["entities"][entity]
    structures = {f"{store}.{column}": model["physical"][store]
                  for store, fields in lineage["fields"].items()
                  for column, source in fields.items() if source == attribute}
    access = {}
    for operation, contracts in lineage["access"].items():
        for ac, comparison in contracts.items():
            scoped = {key: [item for item in values if item.partition(":")[2] == entity]
                      for key, values in comparison.items()}
            if scoped["required"] or scoped["actual"]:
                access.setdefault(operation, {})[ac] = scoped
    gaps = list(lineage["gaps"])
    if not structures:
        gaps.append(f"{attribute} 缺少物理字段映射")
    checks = {key: (history or {}).get(key) for key in ("missing", "null")}
    for key, result in checks.items():
        if result is not True:
            gaps.append(f"历史数据 {key} " + ("不兼容" if result is False else "待核实"))
    consumers = {name: (unknown_value or {}).get(name) for name in model["groups"][group]["consumers"]}
    if not consumers:
        gaps.append("消费者清单待核实")
    for name, result in consumers.items():
        if result is not True:
            gaps.append(f"{name} " + ("不兼容未知值" if result is False else "未知值处理待核实"))
    return dict(structures=structures, access=access, history=checks, consumers=consumers, gaps=gaps)


def query_middleware_impact(roots, target, *, calls=(), limits=None, configured=None):
    """calls 给出已知 (MW, CMP 或 None, AS 或 API) 调用，返回候选影响范围。"""
    from .platform_supply import query_supply
    from ._markdown import iter_v2_entities, prose_only
    from .relations import parse

    roots = tuple(roots)
    if not target.startswith("MW-"):
        raise ValueError(target)
    supply = query_supply(roots, target)
    gaps = list(supply["unresolved"])
    links = {}
    kinds = {}
    for root in roots:
        for path, row, body in iter_v2_entities(root):
            kind = row.get("hierarchy")
            if kind not in {"CMP", "API", "AS", "FT", "UC", "AC"}:
                continue
            key = row["id"]
            if key in kinds:
                raise ValueError(f"{path} {key} 多个主定义")
            kinds[key] = kind
            links[key] = {(verb, ref) for verb, ref, _ in parse(body, prose_only)[0]}

    components = {key for key in links if kinds[key] == "CMP" and ("implements_to", target) in links[key]}
    calls = set(calls)
    for caller, edges in links.items():
        if kinds[caller] not in ("AS", "API"):
            continue
        if ("uses_to", target) in edges:
            calls.add((target, None, caller))
        for verb, component in edges:
            if verb != "uses_to" or component not in components:
                continue
            bindings = {ref for rel, ref in links[component]
                        if rel == "implements_to" and ref.startswith("MW-")}
            if len(bindings) > 1 and (target, component, caller) not in calls:
                gaps.append(f"{component} 多绑定调用待核实")
            calls.add((target, component, caller))

    operations, entries, direct = set(), set(), set()
    for mw, component, caller in calls:
        if mw != target:
            continue
        if component is not None and component not in components:
            gaps.append(f"{component} 未绑定 {target}")
            continue
        if kinds.get(caller) not in ("AS", "API") or caller.split("/")[0] != supply["app"]:
            gaps.append(f"{caller} 调用方待核实")
            continue
        if component is None:
            direct.add(caller)
        (operations if kinds[caller] == "AS" else entries).add(caller)
    if not operations and not entries:
        gaps.append(f"{target} 调用范围待核实")
    entries.update(key for key in links if kinds[key] == "API" and
                   any(("implements_to", op) in links[key] for op in operations))

    def related(keys, relation, kind):
        found = set()
        for key in keys:
            for verb, ref in links[key]:
                if verb == relation and ref.startswith(kind + "-"):
                    if kinds.get(ref) == kind:
                        found.add(ref)
                    else:
                        gaps.append(f"{ref} 待核实")
        return sorted(found)

    # 调用方按同名同单位提供上限和静态配置，运行证据独立返回。
    config = {}
    for key, limit in (limits or {}).items():
        value = (configured or {}).get(key)
        if value is None:
            gaps.append(f"{key} 配置待核实")
        config[key] = dict(limit=limit, configured=value,
                           excess=None if value is None else max(0, value - limit))
    cases = related(entries, "maps_to", "UC")
    return dict(direct=sorted(direct), components=sorted(components), operations=sorted(operations), entries=sorted(entries),
                capabilities=related(operations, "implements_to", "AC"), use_cases=cases,
                features=related(cases, "parent", "FT"), config=config, runtime=supply["runtime"], gaps=sorted(set(gaps)))
