"""按声明及样例凭据还原选用，不能证明实际执行。"""
from collections import defaultdict
from copy import deepcopy


def _evidence(records, key, value):
    evidence = defaultdict(set)
    for record in records:
        evidence[record[key]].add(record[value])
    return evidence


def _select(sample, entries, rows, position):
    evidence = _evidence(sample["judgments"], "condition", "result")
    regular, defaults, denied = set(), set(), set()
    uncertain = False
    for entry in entries:
        ei = entry["implementation"]
        implementation = rows[ei]
        conditions = (entry["condition"], implementation.get("attributes", {}).get("applicability"))
        results = [evidence[c] for c in conditions]
        if any(result not in ({"match"}, {"no_match"}) for result in results):
            uncertain = True
        if all(result == {"match"} for result in results):
            if not entry["authorized"]:
                denied.add(ei)
                continue
            choices = defaults if entry.get("default") else regular
            choices.add(ei)
    if denied:
        return dict(status="blocked", reason="未获执行授权")
    if uncertain:
        return dict(status="paused", reason="条件未知或冲突")
    choices = regular or defaults
    if not choices:
        return dict(status="blocked" if position["required"] else "skipped", reason="无匹配实现")
    if len(choices) == 1:
        return dict(status="selected", implementation=next(iter(choices)))
    return dict(status="paused", reason="互斥冲突须裁决")


def _trace(origin, identity, hops, rows):
    """按当前方案的边界策略逐跳解析。恢复只能回到上次切换前的方案。"""
    stack = [origin]
    trace = [dict(original_bs=origin, current_bs=origin, executor=origin, action="start")]
    for hop in hops:
        executor = hop["executor"]
        current = stack[-1]
        if executor != current and rows[identity]["attributes"]["transmission"] != "shared":
            raise ValueError(f"{identity} 禁止跨方案传递")
        if (executor not in rows[identity]["relations"]["participants"]
                or rows[executor]["attributes"].get("identity") != identity):
            raise ValueError(f"{executor} 缺少 {identity} 身份传递授权或契约映射")
        policies = rows[current]["attributes"].get("identity_policies", [])
        matches = [p for p in policies if p["executor"] == executor and p["boundary"] == hop["boundary"]]
        actions = {p["action"] for p in matches} or {"inherit"}
        action = next(iter(actions)) if len(actions) == 1 else "conflict"
        if action == "switch":
            if executor == current:
                raise ValueError(f"{current} 未跨责任边界")
            stack.append(executor)
        elif action == "restore":
            if len(stack) < 2 or stack[-2] != executor:
                raise ValueError(f"{current} 无法恢复至 {executor}")
            stack.pop()
        trace.append(dict(hop, original_bs=origin, current_bs=stack[-1], action=action,
                          basis=sorted(p["basis"] for p in matches)))
        if action == "conflict":
            break
    return trace


def validate_decisions(rows, index, targets):
    mandatory = {"original_bs", "current_bs"}
    for origin, row in rows.items():
        attrs = row.get("attributes", {})
        if row["type"] == "BI" and not mandatory <= set(attrs["dimensions"]):
            raise ValueError(f"{origin} 缺少原始或当前 BS 维度")
        if row["type"] != "BS":
            continue
        identity = attrs.get("identity")
        if not identity:
            if attrs.get("identity_policies") or attrs.get("decisions"):
                raise ValueError(f"{origin} 缺少专项 BI 声明")
            continue
        if origin not in rows[identity]["relations"]["participants"]:
            raise ValueError(f"{origin} 未获 {identity} 授权")
        dimensions = set(rows[identity]["attributes"]["dimensions"]) - mandatory
        for sample in attrs.get("decisions", []):
            values = _evidence(sample["bindings"], "dimension", "value")
            if values.keys() - dimensions:
                raise ValueError(f"{origin} 不得绑定派生或未声明的 BI 维度")
            result = deepcopy(sample)
            result.update(execution="UNVERIFIED", identity=identity,
                          identity_version=rows[identity]["attributes"]["version"],
                          rule_version=rows[sample["rule"]]["attributes"]["version"])
            trace = result["trace"] = _trace(origin, identity, sample.get("hops", []), rows)
            current = rows[trace[-1]["current_bs"]]["attributes"]
            point = sample["point"]
            if point not in targets:
                raise ValueError(f"{point} 缺少扩展目标")
            entity, position = targets[point]
            if not {"required", "takeover"} <= position.keys():
                raise ValueError(f"{entity} {position['local_id']} 缺少必选或失败接管策略")
            scope = {identity, sample["rule"], point, rows[point]["host"], entity}
            scope.update(hop["executor"] for hop in sample.get("hops", []))
            entries = [g for g in current.get("integrations", [])
                       if point in rows[g["implementation"]]["relations"]["implements"]]
            scope.update(entry["implementation"] for entry in entries)
            scope.update(rows[key]["host"] for key in list(scope) if "host" in rows[key])
            if trace[-1]["action"] == "conflict":
                result.update(status="paused", reason="身份策略冲突")
            elif any(len(values[name]) != 1 for name in dimensions):
                result.update(status="paused", reason="身份不足或冲突")
            elif "integrations" not in current:
                result.update(status="paused", reason="缺少当前 BS 集成声明")
            else:
                result.update(_select(sample, entries, rows, position))
            if "implementation" in result:
                ei = result["implementation"]
                result.update(implementation_version=rows[ei]["attributes"]["version"],
                              authorization="recheck_required")
            if "failed_implementation" in sample:
                if result.get("implementation") != sample["failed_implementation"]:
                    raise ValueError(f"{origin} 失败实现与选用结果不一致")
                result.update(status="takeover", takeover=position["takeover"])
            index[origin].setdefault("_decisions", []).append((scope, result))


def derive_decisions(visible, previous):
    """重放使用历史快照。当前声明只能阻断执行，不能替代执行时的授权核验。"""
    for origin, item in visible.items():
        for scope, result in item.pop("_decisions", []):
            if scope <= visible.keys():
                item.setdefault("decisions", {})[result["local_id"]] = result
        for scope, result in previous.get(origin, {}).get("_decisions", []):
            if not scope <= visible.keys():
                continue
            if "implementation" in result:
                current = result["trace"][-1]["current_bs"]
                grants = visible.get(current, {}).get("selectable_implementations", [])
                evidence = _evidence(result["judgments"], "condition", "result")
                if not any(g["implementation"] == result["implementation"]
                           and evidence[g["condition"]] == {"match"} for g in grants):
                    result["authorization"] = "blocked"
            item.setdefault("decision_history", {})[result["local_id"]] = result
