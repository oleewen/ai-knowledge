"""企业与业务主定义的跨实体约束。"""


def _ancestors(key, parents):
    seen = set()
    while key:
        if key in seen:
            raise ValueError(f"{key} 分解环")
        seen.add(key)
        yield key
        key = parents.get(key)


def _forests(rows):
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
        if rows[key]["type"] in ("EC", "DC"):
            for ancestor in _ancestors(parents.get(key), parents):
                if ancestor in domains:
                    if domains[ancestor] not in _ancestors(domain, parents):
                        raise ValueError(f"{key} 跨责任域分解")
                    break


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


def derive_usage(visible, ownership):
    """过滤后才能沿承接关系汇总证据。未见证据时保持未知。"""
    for item in visible.values():
        if item["type"] == "BS" and "actual_use" in item:
            used = {target for verb, source in item["incoming"] if verb == ownership
                    for link, target in visible[source]["edges"] if link == "observed_use"}
            item["actual_use"] = sorted(used) or None


def validate_business(rows, index):
    _forests(rows)
    handled = {event for row in rows.values() for event in row.get("relations", {}).get("handles", [])}
    libraries = set()
    primary = set()
    for key, row in rows.items():
        if row["type"] == "BE" and key not in handled:
            raise ValueError(f"{key} 缺少事件承接")
        attrs = row.get("attributes", {})
        for proof in attrs.get("usage", []):
            index[key]["edges"].append(("observed_use", proof["capability"]))
        for point in attrs.get("extensions", []):
            _extension(point, row["host"], rows)
        if row["type"] != "BS":
            continue
        index[key]["actual_use"] = None
        if "library" in attrs:
            if attrs["library"] in libraries:
                raise ValueError(f"{key} 逻辑库重复")
            libraries.add(attrs["library"])
        for item in attrs.get("allocations", []):
            index[key]["edges"].append((item["role"], item["capability"]))
            if item["role"] == "primary" and "stage" in item:
                scope = item["capability"], item["stage"], item["scope"]
                if scope in primary:
                    raise ValueError(f"{key} 同一阶段范围主责冲突")
                primary.add(scope)
