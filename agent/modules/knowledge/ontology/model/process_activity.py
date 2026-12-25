"""v2 业务流程图。步骤键由 BP 身份和局部标识组成。"""
import json

def _decode(value):
    return json.loads(value) if isinstance(value, str) else value


def routes(scenario):
    if scenario.get("steps") or scenario.get("main_bp"):
        raise ValueError("SCN 不得重复声明 main_bp 或 steps")
    choices = _decode(scenario.get("alternatives", "{}"))
    sequence = _decode(scenario.get("composition", "[]"))
    if not isinstance(choices, dict) or not isinstance(sequence, list) or bool(choices) == bool(sequence):
        raise ValueError("SCN 必须指定替代或组合路径")
    return choices, sequence


def _require(row, fields, location):
    for field in fields:
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f"{location} 缺少 {field}")


def _controls(bp, steps):
    nodes = {}
    for step in steps:
        _require(step, ("id", "kind"), bp)
        key = step["id"]
        if key in nodes or "#" in key:
            raise ValueError(f"{bp} ST 标识非法或重复 {key}")
        nodes[key] = step
    fields = {
        "execute": ("act", "condition", "completion", "actor", "mode"),
        "call": ("bp", "trigger", "input", "output", "return"),
        "terminate": ("outcome",), "parallel": ("join",), "join": (),
        "wait": ("condition",), "timer": ("condition",), "loop": ("condition",),
        "branch": ("condition",), "exception": ("condition",), "compensate": ("action",),
    }
    edges = {}
    for key, step in nodes.items():
        kind = step["kind"]
        if kind not in fields:
            raise ValueError(f"{bp}#{key} 未知节点 {kind}")
        _require(step, fields[kind], f"{bp}#{key}")
        targets = [step["return"]] if kind == "call" else step.get("next", [])
        if not isinstance(targets, list) or any(not isinstance(t, str) or t not in nodes for t in targets):
            raise ValueError(f"{bp}#{key} 去向无效 {targets}")
        if (kind == "terminate") != (not targets):
            raise ValueError(f"{bp}#{key} 终止或去向错误")
        if kind in ("branch", "parallel", "loop") and len(set(targets)) < 2:
            raise ValueError(f"{bp}#{key} 缺少分支")
        edges[key] = targets

    def reachable(start, stop=None):
        seen = set()
        pending = [start]
        while pending:
            key = pending.pop()
            if key not in seen:
                seen.add(key)
                if key != stop:
                    pending.extend(edges[key])
        return seen

    ends = {key for key, targets in edges.items() if not targets}
    for key, step in nodes.items():
        if step["kind"] == "parallel":
            join = step["join"]
            if nodes.get(join, {}).get("kind") != "join":
                raise ValueError(f"{bp}#{key} 缺少汇合")
            for branch in edges[key]:
                path = reachable(branch, join)
                if join not in path or ends & path:
                    raise ValueError(f"{bp}#{branch} 未汇合到 {join}")
        if step["kind"] == "loop" and not any(key in reachable(t) for t in edges[key]):
            raise ValueError(f"{bp}#{key} 缺少循环回路")
        if not ends & reachable(key):
            raise ValueError(f"{bp}#{key} 无法终止")


def _reference(records, key, kind, field):
    if not isinstance(key, str) or records.get(key, {}).get("hierarchy") != kind:
        raise ValueError(f"{field} 引用无效 {key}")
    return records[key]


def _execute(records, step, mode):
    act = _reference(records, step["act"], "ACT", "act")
    fields = ("target", "input", "output", "outcome", "digital_limit")
    _require(act, fields, step["act"])
    result = {**step, **{key: act[key] for key in fields}}
    for field, kind in (("principal_dc", "DC"), ("responsible_role", "RR"), ("independent_rule", "BR")):
        _reference(records, act.get(field), kind, field)
        result[field] = act[field]
    if "responsible_role" in step:
        _reference(records, step["responsible_role"], "RR", "responsible_role")
        result["responsible_role"] = step["responsible_role"]
    action = _decode(act.get("object_actions"))
    if not isinstance(action, dict):
        raise ValueError("ACT 缺少 object_actions")
    _require(action, ("bo", "action"), step["act"])
    bo = _reference(records, action["bo"], "BO", "object_actions")
    if "transition" in action:
        transitions = {row["id"]: row for row in _decode(bo.get("transitions", "[]"))}
        key = action["transition"]
        if not isinstance(key, str) or key not in transitions:
            raise ValueError(f"BO 转换不存在 {key}")
        result["transition"] = transitions[key]
    result["object_actions"] = action
    options = step.get("mode_map", {})
    candidates = step.get("candidate_pl", [])
    if not isinstance(options, dict) or not isinstance(candidates, list):
        raise ValueError("mode_map 或 candidate_pl 无效")
    for key in candidates:
        _reference(records, key, "PL", "candidate_pl")
    for override in [{}, *options.values()]:
        if not isinstance(override, dict) or override.keys() - {"mode", "actor", "selected_pl"}:
            raise ValueError("模式只允许限定执行方式、执行方和实际产品线")
        assignment = {**step, **override}
        _require(assignment, ("actor", "mode"), step["id"])
        if assignment["mode"] not in ("manual", "auto", "external"):
            raise ValueError("未知执行方式")
        selected = assignment.get("selected_pl", [])
        if not isinstance(selected, list) or any(key not in candidates for key in selected):
            raise ValueError("selected_pl 超出候选范围")
    result.setdefault("selected_pl", [])
    result.update(options.get(mode, {}))
    return result


def walk(records, route, mode, stack=()):
    result = {}
    for bp in route:
        if bp in stack:
            raise ValueError(f"BP 循环归属 {stack} -> {bp}")
        if not isinstance(bp, str) or records.get(bp, {}).get("hierarchy") != "BP":
            raise ValueError(f"缺少 BP {bp}")
        steps = _decode(records[bp].get("steps"))
        if not isinstance(steps, list) or not steps or not all(isinstance(row, dict) for row in steps):
            raise ValueError(f"{bp} 缺少步骤")
        _controls(bp, steps)
        for step in steps:
            result[f"{bp}#{step['id']}"] = _execute(records, step, mode) if step["kind"] == "execute" else step
            if step["kind"] == "call":
                result.update(walk(records, [step["bp"]], mode, (*stack, bp)))
    return result


def validate_process(meta, related, contract):
    records = {key: value.get("meta", value) for key, value in related.items()}
    records[meta["id"]] = meta
    if meta["hierarchy"] == "SCN":
        choices, sequence = routes(meta)
        route = sequence or choices.values()
    else:
        route = [meta["id"]]
    allowed = set(contract["control_node_kinds"]) | {"execute", "call"}
    for key, step in walk(records, route, None).items():
        if step["kind"] not in allowed:
            raise ValueError(f"{key} 节点类型未登记")


def enforce_rules(catalog, host, behavior, point):
    """即使声明的 changes 合法，替代行为也必须保留宿主规则。"""
    records = {key: meta for key, (_, meta, _) in catalog.items()}

    def rules(meta):
        if meta["hierarchy"] == "BP":
            steps = walk(records, [meta["id"]], None)
            return {step["independent_rule"] for step in steps.values() if step["kind"] == "execute"}
        if meta["hierarchy"] == "BR":
            return {meta["id"]}
        return {meta.get("independent_rule")}

    required = {key for key in point["immutable_constraints"] if key.startswith("BR-")}
    required.update(rules(records[host]) - {None})
    if not required.isdisjoint(point["variable"]) or not required <= rules(behavior):
        raise ValueError(f"{host} 扩展不得绕过强制 BR {sorted(required)}")
