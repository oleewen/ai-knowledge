"""企业与业务主定义的跨实体约束。"""
from datetime import datetime

from modules.knowledge.ontology.model.src.identity import validate_decisions


def _ancestors(key, parents):
    seen = set()
    while key:
        if key in seen:
            raise ValueError(f"{key} 分解环")
        seen.add(key)
        yield key
        key = parents.get(key)


def _forests(rows, version):
    parents, domains = {}, {}
    for key, row in rows.items():
        kind = row["type"]
        if kind not in ("BD", "BSD", "EC", "DC"):
            continue
        links = row.get("relations", {})
        if links.get("parent"):
            parents[key] = links["parent"][0]
        if links.get("domain"):
            domains[key] = links["domain"][0]
        if kind == "BSD" and (key in parents) == (key in domains):
            raise ValueError(f"{key} 根须指定 BD，子节点只继承父 BSD 的 BD")

    checked = set()
    for key in parents:
        path = []
        for node in _ancestors(key, parents):
            if node in checked:
                break
            path.append(node)
        checked.update(path)
    for key, domain in domains.items():
        if version == "definitions-2" and rows[key]["type"] == "BSD":
            solution = rows[rows[key]["host"]]
            grants = solution.get("relations", {}).get("authorized_domains", [])
            if grants and set(grants).isdisjoint(_ancestors(domain, parents)):
                raise ValueError(f"{key} 超出 BS 授权域 {domain}")
        if rows[key]["type"] in ("EC", "DC"):
            for ancestor in _ancestors(parents.get(key), parents):
                if ancestor in domains:
                    if domains[ancestor] not in _ancestors(domain, parents):
                        raise ValueError(f"{key} 跨责任域分解")
                    break


def _require_access(key, solution, target, rows):
    provider = rows[target]
    grants = provider.get("relations", {}).get("open_to", [])
    if solution != provider["host"] and solution not in grants:
        raise ValueError(f"{key} 使用的 {target} 未向 {solution} 开放")


def _check_use(key, row, rows):
    links = row.get("relations", {})
    targets = links.get("uses" if row["type"] == "DC" else "auxiliary_domains", [])
    if set(targets).intersection(links.get("primary_domain", [])):
        raise ValueError(f"{key} 主 DC 与辅助 DC 重复")
    for target in targets:
        _require_access(key, row["host"], target, rows)


def _extension(point, host, rows):
    key = point["local_id"]
    source = point.get("source", host)
    identity = point["identity"]
    origin = point.get("source_identity", identity)
    for contract, participant in ((identity, host), (origin, source)):
        bi = rows[contract]
        if participant not in bi["relations"]["participants"]:
            raise ValueError(f"{key} 未获 BI 授权")
        if source != host and bi["attributes"]["transmission"] != "shared":
            raise ValueError(f"{key} BI 禁止跨方案传递")

    required = set(rows[identity]["attributes"]["dimensions"])
    if set(point["bindings"]) != required:
        raise ValueError(f"{key} BI 维度不足或不匹配，禁止套用默认")
    if origin != identity:
        mapping = point.get("mapping", {})
        available = rows[origin]["attributes"]["dimensions"]
        if not mapping.keys() <= set(available) or set(mapping.values()) != required:
            raise ValueError(f"{key} 跨契约映射缺失或无效")
    elif "mapping" in point:
        raise ValueError(f"{key} 同一契约不得重映射")
    if point["strategy"] == "exclusive" and len(point.get("matches", [])) > 1:
        raise ValueError(f"{key} 互斥冲突须裁决")


def _cycle_members(graph):
    """按完成顺序反向遍历强连通分量，避免把环外的调用方也标为成环。"""
    reverse = {node: [] for node in graph}
    for node, targets in graph.items():
        for target in targets:
            reverse[target].append(node)

    seen, order = set(), []
    for start in graph:
        stack = [(start, False)]
        while stack:
            node, leaving = stack.pop()
            if leaving:
                order.append(node)
            elif node not in seen:
                seen.add(node)
                stack.append((node, True))
                stack.extend((target, False) for target in graph[node])

    while order:
        start = order.pop()
        if start not in seen:
            continue
        pending, component = [start], []
        while pending:
            node = pending.pop()
            if node in seen:
                seen.remove(node)
                component.append(node)
                pending.extend(reverse[node])
        if len(component) > 1 or start in graph[start]:
            yield from component


def _warn_dependencies(visible):
    dependencies = {key: {target for verb, target in item["edges"] if verb == "uses"}
                    for key, item in visible.items() if item["type"] == "DC"}
    for key in _cycle_members(dependencies):
        visible[key]["warnings"] = ["DC 静态依赖环，请核实边界、使用目的和相互等待风险"]

    for item in visible.values():
        if item["type"] != "ACT":
            continue
        primary = dict(item["edges"]).get("primary_domain")
        if not primary:
            continue
        auxiliary = {target for verb, target in item["edges"] if verb == "auxiliary_domains"}
        for target in sorted(dependencies[primary] ^ auxiliary):
            side = "主 DC 依赖" if target in dependencies[primary] else "ACT 辅助能力"
            item.setdefault("warnings", []).append(f"{target} 仅见于{side}，请核实")


def derive_domains(visible, ownership):
    """仅用可见路径核实授权，隐藏的授权或上级域不能充当证据。"""
    _warn_dependencies(visible)
    parents, roots, grants = {}, {}, {}
    for key, item in visible.items():
        links = dict(item["edges"])
        if item["type"] in ("DC", "EC"):
            item.setdefault("domain_status", "ASSIGNED" if "domain" in links else "UNVERIFIED")
        elif item["type"] == "BS":
            grants[key] = {target for verb, target in item["edges"] if verb == "authorized_domains"}
        elif item["type"] in ("BD", "BSD"):
            if "parent" in links:
                parents[key] = links["parent"]
            if "domain" in links:
                roots[key] = links["domain"]

    for key, item in visible.items():
        if item["type"] != "BSD":
            continue
        host = dict(item["edges"]).get(ownership)
        domain = next((roots[node] for node in _ancestors(key, parents) if node in roots), None)
        if domain and key not in roots:
            item["edges"].append(("domain", domain))
        authorized = host in grants and not grants[host].isdisjoint(_ancestors(domain, parents))
        item["authorization"] = "PASS" if authorized else "UNVERIFIED"


def derive_usage(visible, ownership):
    """过滤后才能沿承接关系汇总证据。未见证据时保持未知。"""
    for item in visible.values():
        if item["type"] == "BS" and "actual_use" in item:
            used = {target for verb, source in item["incoming"] if verb == ownership
                    for link, target in visible[source]["edges"] if link == "observed_use"}
            item["actual_use"] = sorted(used) or None


def _check_object(key, attrs):
    for part in attrs.get("components", []):
        if part.get("independent_identity") and part.get("independent_lifecycle"):
            raise ValueError(f"{key} {part['local_id']} 有独立身份和生命周期，须另建 BO")
    dimensions = {}
    for dimension in attrs.get("state_dimensions", []):
        states = dimensions[dimension["local_id"]] = set(dimension["states"])
        if dimension["initial"] not in states or not states.issuperset(dimension["terminal"]):
            raise ValueError(f"{key} {dimension['local_id']} 初始或终止状态不属于该维度")
    for transition in attrs.get("transitions", []):
        states = dimensions.get(transition["dimension"], ())
        if transition["from"] not in states or transition["to"] not in states:
            raise ValueError(f"{key} 转换 {transition['local_id']} 两端须属于同一已声明维度")


def _check_writes(key, writes, rows):
    if len(writes) > 1:
        raise ValueError(f"{key} 一次最多变更一个 BO 实例")
    for write in writes:
        obj = rows[write["bo"]].get("attributes", {})
        parts = {part["local_id"] for part in obj.get("components", [])}
        if not parts.issuperset(write.get("components", [])):
            raise ValueError(f"{key} 引用的组成部分不属于 {write['bo']}")
        transitions = {t["local_id"] for t in obj.get("transitions", [])}
        if not transitions.issuperset(write.get("transitions", [])):
            raise ValueError(f"{key} 引用的转换不属于 {write['bo']}")


_POSITION_TARGETS = {"activity", "subprocess", "extension_point"}
_ARRANGEMENT = {"primary_role", "executing_role", "service_mode"}


def _extension_targets(rows):
    targets = {}
    for row in rows:
        if row["type"] not in ("BP", "ACT", "BR"):
            continue
        field = "activities" if row["type"] == "BP" else "extension_positions"
        for position in row.get("attributes", {}).get(field, []):
            point = position.get("extension_point")
            if not point:
                continue
            if point in targets:
                raise ValueError(f"{point} 对应多个扩展目标")
            targets[point] = (row["local_id"], position)
    return targets


def _check_calls(rows, index):
    """静态检查所有声明的调用路径，EP 到 EI 的反向边仅供查环，不代表选用。"""
    calls = {key: set() for key, item in index.items() if item["type"] in ("BP", "ACT", "BR", "EP", "EI")}
    for key in calls:
        for verb, target in index[key]["edges"]:
            if verb == "implements":
                calls[target].add(key)
            elif verb in ("extension_point", "calls_points"):
                _require_access(key, rows[key]["host"], rows[target]["host"], rows)
                calls[key].add(target)
            elif verb in ("activity", "rules", "subprocess", "calls_processes"):
                calls[key].add(target)
    recursive = sorted(_cycle_members(calls))
    if recursive:
        raise ValueError(f"{', '.join(recursive)} 子流程或扩展调用递归")


def _check_positions(key, positions):
    for position in positions:
        if len(_POSITION_TARGETS.intersection(position)) + ("control" in position) != 1:
            raise ValueError(f"{key} {position['local_id']} 须指定唯一的 ACT、子 BP、EP 或控制节点")
        if (position.get("control") == "loop") != ("exit_condition" in position):
            raise ValueError(f"{key} {position['local_id']} 仅业务循环须声明退出条件")
        if "activity" not in position and _ARRANGEMENT.intersection(position):
            raise ValueError(f"{key} {position['local_id']} 仅活动引用可绑定角色和服务方式")


def derive_positions(visible, rows):
    """实体边按目标去重，另按局部标识保留可见的每次引用。"""
    for point, (entity, position) in _extension_targets(rows).items():
        if point in visible and entity in visible:
            visible[point]["target"] = dict(entity=entity, position=position["local_id"])
    for row in rows:
        if row["type"] != "BP" or row["local_id"] not in visible:
            continue
        positions = {}
        for position in row.get("attributes", {}).get("activities", []):
            if any(position[field] not in visible for field in _POSITION_TARGETS.intersection(position)):
                continue
            positions[position["local_id"]] = {
                key: value for key, value in position.items()
                if key != "local_id" and (key in ("control", "service_mode", "exit_condition", "required", "takeover") or value in visible)
            }
        visible[row["local_id"]]["positions"] = positions


def _check_integrations(solution, entries, rows):
    seen = set()
    for entry in entries:
        implementation = entry["implementation"]
        scope = implementation, entry["condition"]
        if scope in seen:
            raise ValueError(f"{solution} 对 {implementation} 同一条件重复声明集成")
        seen.add(scope)
        if entry["authorized"]:
            point = rows[implementation]["relations"]["implements"][0]
            _require_access(solution, solution, rows[point]["host"], rows)


def derive_integrations(visible, rows):
    """只提供当前 BS 声明的候选及其条件，不判定运行时是否命中。"""
    for row in rows:
        key = row["local_id"]
        if row["type"] != "BS" or key not in visible:
            continue
        candidates = visible[key]["selectable_implementations"] = []
        for entry in row.get("attributes", {}).get("integrations", []):
            implementation = entry["implementation"]
            if not entry["authorized"] or implementation not in visible:
                continue
            links = dict(visible[implementation]["edges"])
            if "belongs_to" not in links or "implements" not in links:
                continue
            point = visible[links["implements"]]
            capability = dict(point["edges"]).get("belongs_to")
            if "target" in point and capability and "belongs_to" in dict(visible[capability]["edges"]):
                candidates.append(entry.copy())


def derive_transitions(visible, rows):
    """只在 ACT 和写入的 BO 均可见时公开局部转换路径。"""
    for row in rows:
        if row["type"] != "ACT" or row["local_id"] not in visible:
            continue
        for write in row.get("attributes", {}).get("writes", []):
            if write["bo"] in visible and write.get("transitions"):
                visible[row["local_id"]]["triggers"] = [
                    f"{write['bo']}/{local}" for local in write["transitions"]
                ]


def _instant(key, value):
    try:
        stamp = datetime.fromisoformat(value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        raise ValueError(f"{key} 业务时间格式错误") from None
    if stamp.tzinfo is None:
        raise ValueError(f"{key} 业务时间缺少时区")
    return stamp


def _event_facts(key, observations):
    """按 BE 内的事实身份归并样例，技术消息只提供通知线索。"""
    facts, messages = {}, {}
    for observation in observations:
        record = observation.copy()
        identity = record.pop("fact_id")
        message = record.pop("message_id", None)
        if facts.setdefault(identity, record) != record:
            raise ValueError(f"{key} {identity} 同一事实的记录冲突")
        if message:
            messages.setdefault(identity, set()).add(message)
    notifications = set().union(*messages.values())
    if key in facts or key in notifications or not notifications.isdisjoint(facts):
        raise ValueError(f"{key} 事件定义、事实和消息身份须分离")
    originals = {}
    for identity, record in facts.items():
        if "revokes" in record and "corrects" in record:
            raise ValueError(f"{key} {identity} 更正与撤销不能合并声明")
        original = record.get("revokes") or record.get("corrects")
        if bool(original) != ("basis" in record):
            raise ValueError(f"{key} {identity} 须同时保留原事实引用和更正或撤销依据")
        if original:
            if original not in facts or _instant(key, facts[original]["occurred_at"]) > _instant(key, record["occurred_at"]):
                raise ValueError(f"{key} {identity} 原事实不存在或发生在变更之后")
            originals[identity] = original
        if _instant(key, record["confirmed_at"]) < _instant(key, record["occurred_at"]):
            raise ValueError(f"{key} {identity} 确认时间早于发生时间")
        record["message_ids"] = sorted(messages.get(identity, ()))
    for identity in originals:
        if identity in _ancestors(originals[identity], originals):
            raise ValueError(f"{key} {identity} 原事实引用成环")
    return facts


def _check_consumptions(rows, index):
    pending = {(event, identity) for event, item in index.items()
               for identity, fact in item.get("facts", {}).items() if "basis" in fact}
    for key, row in rows.items():
        for use in row.get("attributes", {}).get("consumptions", []):
            if (use["mode"] == "new") != ("after" in use):
                raise ValueError(f"{key} 仅等待新事实时须指定起算时点")
            cutoff = _instant(key, use["after"]) if "after" in use else None
            if "fact_id" not in use:
                continue
            fact = index[use["event"]]["facts"].get(use["fact_id"])
            if not fact:
                raise ValueError(f"{key} 引用的事实不存在")
            if cutoff and _instant(key, fact["occurred_at"]) <= cutoff:
                raise ValueError(f"{key} 已有事实不能作为指定时点后的新事实")
            if "basis" in fact:
                if "review_rule" not in use:
                    raise ValueError(f"{key} 更正或撤销须按 BR 复评，禁止级联撤销")
                pending.discard((use["event"], use["fact_id"]))
    if pending:
        event, identity = min(pending)
        raise ValueError(f"{event} {identity} 缺少关联复评流程")


def derive_consumptions(visible, rows):
    """按可见的 BP、BE 和复评规则保留每次消费的事实依据。"""
    for row in rows:
        uses = row.get("attributes", {}).get("consumptions", [])
        if uses and row["local_id"] in visible:
            visible[row["local_id"]]["consumptions"] = [
                use.copy() for use in uses if use["event"] in visible
                and ("review_rule" not in use or use["review_rule"] in visible)
            ]


def validate_business(rows, index, version):
    _forests(rows, version)
    handled = {event for row in rows.values() for event in row.get("relations", {}).get("handles", [])}
    libraries = set()
    scenarios = {}
    primary = set()
    for key, row in rows.items():
        if version == "definitions-2" and row["type"] in ("DC", "EC"):
            if row.get("relations", {}).get("domain") == []:
                index[key]["domain_status"] = "UNASSIGNED"
        if version == "definitions-2" and row["type"] in ("DC", "ACT"):
            _check_use(key, row, rows)
        attrs = row.get("attributes", {})
        if row["type"] == "BE":
            if version == "definitions-1" and key not in handled:
                raise ValueError(f"{key} 缺少事件承接")
            if version == "definitions-2":
                index[key].update({field: attrs[field] for field in ("subject", "scope", "credential", "identity_basis")})
                index[key]["facts"] = _event_facts(key, attrs.get("observations", []))
        if version == "definitions-2" and row["type"] == "EP" and attrs:
            for field in ("inputs", "outputs", "invariants", "variation_scope"):
                if field not in attrs:
                    raise ValueError(f"{key} 扩展契约缺少 {field}")
        if version == "definitions-2" and row["type"] == "EI":
            if _ARRANGEMENT.intersection(attrs) and attrs.get("kind") != "operating_mode":
                raise ValueError(f"{key} 仅运作方式 EI 可绑定角色和服务方式")
        if version == "definitions-2" and row["type"] == "SCN" and attrs:
            for field in ("goal", "trigger", "scope", "result"):
                if field not in attrs:
                    raise ValueError(f"{key} 场景缺少 {field}")
            identity = row["host"], attrs["goal"], attrs["result"]
            if identity in scenarios:
                raise ValueError(f"{key} 相同目标和结果须复用 {scenarios[identity]}")
            scenarios[identity] = key
            index[key].update(goal=attrs["goal"], result=attrs["result"])
        if version == "definitions-2" and row["type"] == "ACT":
            _check_writes(key, attrs.get("writes", []), rows)
        if version == "definitions-2" and row["type"] == "BO":
            _check_object(key, attrs)
        if version == "definitions-2" and row["type"] == "BP":
            _check_positions(key, attrs.get("activities", []))
            if ("intermediate_states" in attrs) != ("recovery" in attrs):
                raise ValueError(f"{key} 跨活动中间状态与恢复方式须一并说明")
        for proof in attrs.get("usage", []):
            index[key]["edges"].append(("observed_use", proof["capability"]))
        for point in attrs.get("extensions", []):
            _extension(point, row["host"], rows)
        if row["type"] != "BS":
            continue
        if version == "definitions-1":
            index[key]["actual_use"] = None
        if "library" in attrs:
            if attrs["library"] in libraries:
                raise ValueError(f"{key} 逻辑库重复")
            libraries.add(attrs["library"])
        if version == "definitions-2":
            _check_integrations(key, attrs.get("integrations", []), rows)
            for decision in attrs.get("decisions", []):
                _instant(key, decision["business_time"])
        for item in attrs.get("allocations", []):
            index[key]["edges"].append((item["role"], item["capability"]))
            if item["role"] == "primary" and "stage" in item:
                # 未单列结果时保留按 EC 判重的既有约束。
                result = item.get("result", item["capability"])
                scope = result, item["stage"], item["scope"]
                if scope in primary:
                    raise ValueError(f"{key} 同一阶段范围主责冲突")
                primary.add(scope)
    if version == "definitions-2":
        _check_consumptions(rows, index)
        targets = _extension_targets(rows.values())
        _check_calls(rows, index)
        validate_decisions(rows, index, targets)
