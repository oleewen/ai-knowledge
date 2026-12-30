"""数据与质量章节只引用业务定义。完整快照校验后，按可见范围派生证据。"""


def _within(use, limit):
    return (set(use["purposes"]) <= set(limit["purposes"])
            and set(use["recipients"]) <= set(limit["recipients"])
            and (not use["reshare"] or limit["reshare"]))


def _sharing(rows):
    policies = {}
    for key, row in rows.items():
        for policy in row.get("attributes", {}).get("data_sharing", []):
            ref = policy["field"]
            if ref in policies:
                raise ValueError(f"{ref} 共享声明重复")
            for target in (ref.partition("/")[0], policy["role"], policy["rule"]):
                if rows[target]["host"] != key:
                    raise ValueError(f"{key} 共享声明跨方案 {target}")
            for actor in (policy["role"], policy["rule"]):
                limits = rows[actor].get("attributes", {}).get("data_access")
                if limits is not None and not any(
                        limit["field"] == ref and _within(policy, limit) for limit in limits):
                    raise ValueError(f"{ref} 超出 {actor} 的数据权限")
            policies[ref] = policy
    return policies


_APPLIES_TO = {"solution", "capability", "scenario", "process", "activity", "line", "service", "event"}


def _subjects(req):
    return {req[name].partition("#")[0] for name in _APPLIES_TO.intersection(req)}


def _sources(rows):
    return {f"{row['local_id']}/{field['local_id']}": field["source"]
            for row in rows if row["type"] == "BO"
            for field in row.get("attributes", {}).get("fields", []) if "source" in field}


def _lineage(ref, sources):
    seen = {ref}
    while ref in sources:
        ref = sources[ref]
        if ref in seen:
            raise ValueError(f"{ref} 投影来源成环")
        seen.add(ref)
        yield ref


def validate_quality(rows):
    sources = _sources(rows.values())
    policies = _sharing(rows)
    for key, row in rows.items():
        for topic in ("data_quality", "data_lifecycle"):
            for item in row.get("attributes", {}).get(topic, []):
                if rows[item["field"].partition("/")[0]]["host"] != key or (
                        "rule" in item and rows[item["rule"]]["host"] != key):
                    raise ValueError(f"{key} {topic} 跨方案")
        for req in row.get("attributes", {}).get("nfrs", []):
            targets = _subjects(req)
            if not targets or any(target != key and rows[target].get("host") != key for target in targets):
                raise ValueError(f"{key} {req['local_id']} 须声明本方案的适用对象")
        if row["type"] != "BO":
            continue
        for field in row.get("attributes", {}).get("fields", []):
            if "standard" in field and field["standard"].partition("/")[0] != row["host"]:
                raise ValueError(f"{key} 数据标准须属于本方案")
            ref = f"{key}/{field['local_id']}"
            use = policies.get(ref)
            for source in _lineage(ref, sources):
                limit = policies.get(source)
                if not limit:
                    continue
                host = row["host"]
                if host not in limit["recipients"] or (use and not _within(use, limit)):
                    raise ValueError(f"{ref} 超出来源共享授权")
                if use and not limit["reshare"] and set(use["recipients"]) - {host}:
                    raise ValueError(f"{ref} 来源禁止再共享")


def _derive_nfrs(visible, rows):
    # 只沿显式的局部引用反查，不从宿主关系推断质量承接或目标。
    reports, designs = {}, {}
    for row in rows:
        key = row["local_id"]
        if key not in visible:
            continue
        for req in row.get("attributes", {}).get("nfrs", []):
            if not _subjects(req) <= visible.keys():
                continue
            local = req["local_id"]
            report = dict(requirement=req.copy(), design={}, implementation={},
                          runtime="UNVERIFIED", end_to_end="UNVERIFIED")
            visible[key].setdefault("nfrs", {})[local] = reports[f"{key}/{local}"] = report
    for row in rows:
        key = row["local_id"]
        if key not in visible:
            continue
        for design in row.get("attributes", {}).get("nfr_designs", []):
            report = reports.get(design["requirement"])
            if report:
                ref = f"{key}/{design['local_id']}"
                report["design"][ref] = design.copy()
                designs[ref] = report
    for row in rows:
        if row["type"] != "AS":
            continue
        key = f"{row['host']}/{row['local_id']}"
        system = key
        for _ in range(3):  # AS → MS → APP → SYS
            system = dict(visible.get(system, {}).get("edges", [])).get("belongs_to")
        for proof in row.get("attributes", {}).get("nfr_implementations", []):
            report = designs.get(proof["design"])
            if report and system == proof["design"].partition("/")[0]:
                report["implementation"].setdefault(key, []).append(proof.copy())
    for report in reports.values():
        for stage in ("design", "implementation"):
            if not report[stage]:
                report[stage] = "UNVERIFIED"


def derive_quality(visible, rows):
    sources = _sources(rows)
    _derive_nfrs(visible, rows)
    for row in rows:
        key = row["local_id"]
        if key not in visible:
            continue
        attrs = row.get("attributes", {})
        for topic in ("data_quality", "data_lifecycle"):
            if topic in attrs:
                visible[key][topic] = [
                    item.copy() for item in attrs[topic]
                    if item["field"].partition("/")[0] in visible
                    and ("rule" not in item or item["rule"] in visible)
                ]
        if row["type"] == "BR" and "condition" in attrs:
            visible[key]["condition"] = attrs["condition"]
        if row["type"] == "BS" and "data_sharing" in attrs:
            sharing = visible[key]["data_sharing"] = {}
            for policy in attrs["data_sharing"]:
                refs = (policy["field"].partition("/")[0], policy["role"], policy["rule"], *policy["recipients"])
                lineage = _lineage(policy["field"], sources)
                if (all(target in visible for target in refs)
                        and all(source.partition("/")[0] in visible for source in lineage)):
                    sharing[policy["field"]] = dict(policy, actual_permission="UNVERIFIED")
        if row["type"] == "BS" and "data_standards" in attrs:
            visible[key].setdefault("data_dictionary", {})
            visible[key]["data_standards"] = {s["local_id"]: s.copy() for s in attrs["data_standards"]}
        if row["type"] == "BO" and row["host"] in visible and "fields" in attrs:
            dictionary = visible[row["host"]].setdefault("data_dictionary", {})
            for field in attrs["fields"]:
                if "source" in field and field["source"].partition("/")[0] not in visible:
                    continue
                dictionary[f"{key}/{field['local_id']}"] = field.copy()
