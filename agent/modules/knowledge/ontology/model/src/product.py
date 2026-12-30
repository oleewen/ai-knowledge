"""产品线内嵌服务、系统承接和业务数字化的只读核对。"""
from collections import deque


def _targets(item, verb):
    return {target for link, target in item["edges"] if link == verb}


def _check_access(ref, solution, service, rows):
    line = ref.partition("#")[0]
    if rows[line]["host"] == solution:
        return
    if "open_to" in service and solution not in service["open_to"]:
        raise ValueError(f"{ref} 服务未向 {solution} 开放")
    for dc in service["supplies"]:
        if solution not in rows[dc].get("relations", {}).get("open_to", []):
            raise ValueError(f"{ref} 的 {dc} 未向 {solution} 开放")


def _case_line(case, graph):
    # UC → FT → PD → PL 的任一跳缺失时不能核实归属。
    for verb in ("belongs_to", "belongs_to", "line"):
        case = dict(graph[case]["edges"]).get(verb)
        if not case:
            return None
    return case


def _position(record, rows):
    process, local = record["process"], record["position"]
    for pos in rows[process].get("attributes", {}).get("activities", []):
        if pos["local_id"] == local and "activity" in pos:
            return pos["activity"]
    raise ValueError(f"{process}/{local} 不是活动位置")


_CONTEXT = ("scenario", "identity", "implementation")


def _scope_key(record):
    return tuple(record.get(field) for field in ("process", "position", *_CONTEXT))


def _check_requirements(rows, index):
    # 活动级承接不能代替具体位置的证据。要求保存在 BS 的业务数字化章节。
    cases = {}
    for key, row in rows.items():
        if row["type"] != "UC":
            continue
        for scope in row.get("attributes", {}).get("activity_scopes", []):
            if "position" not in scope:
                continue
            if "process" not in scope or _position(scope, rows) != scope["activity"]:
                raise ValueError(f"{key} 活动与流程位置不符")
            cases.setdefault(_scope_key(scope), []).append(key)

    for key, row in rows.items():
        if row["type"] != "BS":
            continue
        for req in row["attributes"].get("digitalization", []):
            _position(req, rows)
            location = f"{req['process']}/{req['position']}"
            if rows[req["process"]]["host"] != key:
                raise ValueError(f"{key} 数字化要求跨方案")
            if req["mode"] == "manual":
                continue
            for case in cases.get(_scope_key(req), []):
                if "line" in req and req["line"] != _case_line(case, index):
                    continue
                services = rows[case].get("relations", {}).get("undertakes", [])
                if "service" in req and req["service"] not in services:
                    continue
                break
            else:
                raise ValueError(f"{location} 缺少符合数字化要求的 UC 承接")


def validate_products(rows, index):
    catalog = {f"{key}#{service['local_id']}": service
               for key, row in rows.items() if row["type"] == "PL"
               for service in row.get("attributes", {}).get("services", [])}
    for ref, service in catalog.items():
        for solution in service.get("open_to", []):
            _check_access(ref, solution, service, rows)

    for key, row in rows.items():
        if row["type"] == "UC":
            line = _case_line(key, index)
            for ref in row.get("relations", {}).get("undertakes", []):
                if ref.partition("#")[0] != line:
                    raise ValueError(f"{key} 对 {ref} 只能消费，不能跨产品线承接")
        if row["type"] != "PL":
            continue
        services = row.get("attributes", {}).get("services", [])
        for source in [row.get("relations", {}), *services]:
            for ref in source.get("consumes", []):
                if ref.partition("#")[0] == key:
                    raise ValueError(f"{key} 须消费其他产品线的服务")
                _check_access(ref, row["host"], catalog[ref], rows)


    _check_requirements(rows, index)


def _visible_scope(record, visible):
    if any(record[field] not in visible for field in (*_CONTEXT, "activity", "role", "process", "line")
           if field in record):
        return False
    if "service" in record and record["service"].partition("#")[0] not in visible:
        return False
    return "position" not in record or record["position"] in visible[record["process"]]["positions"]


def _visible_services(source, verb, visible):
    return [ref for ref in source.get(verb, []) if ref.partition("#")[0] in visible]


def derive_products(visible, rows):
    for row in rows:
        key = row["local_id"]
        if key not in visible:
            continue
        if row["type"] == "BS" and "digitalization" in row["attributes"]:
            visible[key]["digitalization"] = [
                req.copy() for req in row["attributes"]["digitalization"]
                if _visible_scope(req, visible)
            ]
        if row["type"] == "UC":
            case = visible[key]
            case["activity_scopes"] = [
                scope.copy() for scope in row.get("attributes", {}).get("activity_scopes", [])
                if _visible_scope(scope, visible)
            ]
            case["execution"] = "UNVERIFIED"
            if _case_line(key, visible):
                case["undertakes"] = _visible_services(row.get("relations", {}), "undertakes", visible)
            else:
                case["edges"] = [edge for edge in case["edges"] if edge[0] != "undertakes"]
        if row["type"] != "PL":
            continue
        line = visible[key]
        line["consumes"] = _visible_services(row.get("relations", {}), "consumes", visible)
        planned = _targets(line, "plans")
        supplied = _targets(line, "supplies")
        line["planned_only"] = sorted(planned - supplied)
        line["supplied_only"] = sorted(supplied - planned)
        services = line["services"] = {}
        for service in row.get("attributes", {}).get("services", []):
            entry = services[service["local_id"]] = {
                field: [key for key in service[field] if key in visible]
                for field in ("supplies", "open_to") if field in service
            }
            entry["consumes"] = _visible_services(service, "consumes", visible)

    for case in visible.values():
        if case["type"] == "UC":
            _compare_paths(case, visible)


def _paths(start, goals, verb, visible):
    pending = deque([[start]])
    seen = {start}
    while pending:
        path = pending.popleft()
        for target in sorted(_targets(visible[path[-1]], verb) - seen):
            seen.add(target)
            if target in goals:
                yield dict(kind=verb, path=path + [target])
            pending.append(path + [target])


def _compare_paths(case, visible):
    activities = case["activity_dcs"] = {}
    services = case["service_dcs"] = {}
    for act in sorted(_targets(case, "activities")):
        activities[act] = sorted(_targets(visible[act], "primary_domain")
                                 | _targets(visible[act], "auxiliary_domains"))
    for ref in case.get("undertakes", []):
        line, _, local = ref.partition("#")
        services[ref] = sorted(visible[line]["services"][local]["supplies"])
    left = set().union(*activities.values())
    right = set().union(*services.values())
    paths = case["dc_paths"] = [dict(kind="same", path=[dc]) for dc in sorted(left & right)]
    for source, targets in ((left, right), (right, left)):
        for dc in sorted(source):
            for verb in ("parent", "uses"):
                paths.extend(_paths(dc, targets, verb, visible))
    explained = {p["path"][i] for p in paths for i in (0, -1)}
    for side, capabilities in (("ACT", left), ("PL 服务", right)):
        for dc in sorted(capabilities - explained):
            case.setdefault("warnings", []).append(f"仅经 {side} 追溯到 {dc}，请核实两路能力差异")
