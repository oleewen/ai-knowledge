"""按实际产品和逻辑库追溯 v2 系统承接。"""
import json

from modules.knowledge.ontology.model.edge_rules import detail_pairs, entry_routes

from modules.knowledge.federation.identity_contract import query_identity
from modules.knowledge.federation.process_activity import replay
from modules.knowledge.federation.topology import for_bundle


def _catalog(business, roots):
    world = for_bundle(business, consumers=roots)
    if world.consumer_roots - world.readable:
        raise ValueError("消费库不可读，无法核实承接")
    return _catalog_rows(world)


def _catalog_rows(world):
    rows = {}
    for row in world.records:
        profile = row["profile"]
        if not profile or profile.model_version != "v2":
            continue
        if not row["valid"] or profile.id in rows:
            raise ValueError(f"{profile.id} 无效或重复主定义 {row['path']}")
        rows[profile.id] = dict(row, parent_root=world.parents.get(row["root"]))
    return rows


def _refs(row, verb, kind):
    return {key for edge, key, _ in row["edges"]
            if edge == verb and key.split("/")[-1].startswith(kind + "-")}


def _parent(rows, key, *kinds):
    owners = {target for verb, target, _ in rows[key]["edges"] if verb == "parent"}
    if len(owners) != 1:
        raise ValueError(f"{key} 需唯一归属 {kinds}")
    owner, = owners
    if owner not in rows or rows[owner]["profile"].hierarchy not in kinds:
        raise ValueError(f"{key} 缺少有效主归属 {owner}")
    if kinds != ("PL",) and rows[key]["root"] != rows[owner]["root"]:
        raise ValueError(f"{key} 跨系统归属 {owner}")
    return owner


def _uc_product(rows, key):
    feature = _parent(rows, key, "FT")
    owner = _parent(rows, feature, "PM", "PD")
    return _parent(rows, owner, "PD") if owner.startswith("PM-") else owner


def candidate_lines(business, roots, dc):
    """DC 只给出候选，不据此判定某个步骤已数字化。"""
    rows = _catalog(business, roots)
    if rows[dc]["profile"].hierarchy != "DC":
        raise ValueError(dc)
    return sorted(key for key, row in rows.items() if row["profile"].hierarchy == "PL"
                  and dc in _refs(row, "supports_to", "DC"))


def _systems(rows, product):
    products = {k for k, row in rows.items() if row["profile"].hierarchy == "PD"}
    if product is not None and product not in products:
        raise ValueError(product)
    pairs, libraries = {}, set()
    for key, row in rows.items():
        if row["profile"].hierarchy != "SYS":
            continue
        owners = set().union(*(_refs(row, v, "PD") for v in ("maps_to", "mapped_by", "implements_to")))
        if len(owners) != 1 or not owners <= products:
            raise ValueError(f"{key} 需要唯一主产品 PD")
        pd, = owners
        if pd in pairs or row["root"] in libraries or rows[pd]["root"] != row["root"]:
            raise ValueError(f"{pd} 无法确定唯一维护 SYS")
        _parent(rows, pd, "PL")
        pairs[pd] = key
        libraries.add(row["root"])
    if products != pairs.keys():
        raise ValueError(f"{sorted(products - pairs.keys())} 缺少 SYS")
    result = {sys: [] for pd, sys in pairs.items() if product is None or product == pd}
    for key, row in rows.items():
        if row["profile"].hierarchy == "PM":
            sys = pairs[_parent(rows, key, "PD")]
            if sys in result:
                result[sys].append(key)
    return {key: sorted(modules) for key, modules in result.items()}


def product_systems(business, roots, product):
    return _systems(_catalog(business, roots), product)


def trace_delivery(business, roots, product, scenario, mode, *, identity=None,
                   values=None, step=None, role=None, sources=None):
    """仅确认有直接活动依据、身份和实际步骤都匹配的用例。"""
    rows = _catalog(business, roots)
    systems = _systems(rows, product)
    steps = replay(business, scenario, mode)["steps"]
    candidates, matches, gaps = {}, {}, []
    for key, row in rows.items():
        uc = row["profile"]
        if uc.hierarchy != "UC":
            continue
        owners = [s for s in systems if rows[s]["root"] == row["root"]]
        if len(owners) != 1:
            continue
        pd = _uc_product(rows, key)
        line = _parent(rows, pd, "PL")
        position = uc.usage_scope
        node = steps.get(position, {})
        if (line not in node.get("selected_pl", []) or
                node["act"] not in _refs(row, "implements_to", "ACT") or
                uc.role != node["responsible_role"] or
                (step and step != position) or (role and role != uc.role) or
                (identity and identity != uc.identity_contract)):
            continue
        expected = json.loads(uc.condition or "{}")
        if any(k in (values or {}) and values[k] != v for k, v in expected.items()):
            continue
        candidates[key] = dict(system=owners[0], product=pd, line=line, step=position, act=node["act"],
                               role=uc.role, dc=node["principal_dc"], trigger=uc.trigger)
        if not identity or not step or not role:
            gaps.append(f"{key} 需 BI、步骤和角色")
            continue
        supplied = values or {}
        checked = query_identity(row["root"], identity, values=supplied,
                                 sources=sources if sources is not None else
                                 {k: "explicit" for k in supplied})
        if checked["status"] != "PASS" or not expected.keys() <= supplied.keys():
            gaps.append(f"{key} BI 取值待核实")
            continue
        if uc.client_only:
            if uc.sc_ref:
                gaps.append(f"{key} 纯端侧声明与 SC 冲突")
            else:
                matches[key] = dict(candidates[key], service=None, entries={})
            continue
        if uc.sc_ref not in rows:
            gaps.append(f"{key} 缺少 SC 主定义")
            continue
        evidence = _service(rows, uc.sc_ref, key)
        if evidence["system"] != owners[0] or node["principal_dc"] not in evidence["contributions"]:
            gaps.append(f"{uc.sc_ref} 未核实本系统对 {node['principal_dc']} 的贡献")
            continue
        if not evidence["entries"]:
            gaps.append(f"{uc.sc_ref} 缺少 AC")
        matches[key] = dict(candidates[key], **evidence)
    if len(matches) > 1:
        matches.clear()
        gaps.append("多个适用 UC，需补充区分条件")
    if not candidates:
        gaps.append("未找到直接承接实际步骤的 UC")
    lines = {_parent(rows, k, "PL") for k, r in rows.items()
             if r["profile"].hierarchy == "PD" and product in (None, k)}
    capabilities = {node["principal_dc"] for pos, node in steps.items()
                    if lines.intersection(node.get("selected_pl", [])) and (not step or step == pos)
                    and (not role or role == node["responsible_role"])}
    libraries = {rows[s]["root"] for s in systems}
    bound = {r["profile"].sc_ref for r in rows.values() if r["profile"].hierarchy == "UC"
             and _refs(r, "implements_to", "ACT")}
    indirect = sorted(k for k, r in rows.items() if r["profile"].hierarchy == "SC"
                      and k not in bound and r["root"] in libraries and _refs(r, "implements_to", "DC") & capabilities)
    return dict(matches=matches, candidates=candidates, gaps=gaps, service_candidates=indirect)


def _entry_targets(api, system_root, lookup, *, require_all):
    """事件传播要求全部路径可核实，服务查询按路径去重。"""
    status, routes, _ = entry_routes(api)
    if status != "PASS":
        return []
    hosts = _refs(api, "implements_to", "MS")
    verified = set()
    for operation in routes:
        service = lookup(operation)
        if (not service or service["profile"].hierarchy != "AS" or service["root"] != api["root"]
                or _refs(service, "implements_to", "MS") != hosts):
            return []
        targets = _refs(service, "implements_to", "AC")
        if require_all and not targets:
            return []
        for key in targets:
            capability = lookup(key)
            if (not capability or capability["profile"].hierarchy != "AC"
                    or capability["root"] != system_root
                    or _refs(capability, "implements_to", "MS") != hosts):
                if require_all:
                    return []
                continue
            verified.add(key)
    return sorted(verified)


def clause_impact(business, roots, capability, clause):
    """按系统条款和操作承担范围反查声明的入口，不推断实际执行。"""
    rows = _catalog(business, roots)
    ac = rows.get(capability)
    entries, gaps = [], []
    result = dict(capability=capability, clause=clause, entries=entries, gaps=gaps, status="UNVERIFIED")
    if (not ac or ac["profile"].hierarchy != "AC"
            or sum(key == clause for key, _ in detail_pairs(ac, "条款")) != 1):
        gaps.append(f"{capability} {clause} 条款缺失或不唯一")
        return result
    hosts = _refs(ac, "implements_to", "MS")
    for operation, service in sorted(rows.items()):
        if service["profile"].hierarchy != "AS" or capability not in _refs(service, "implements_to", "AC"):
            continue
        if (service["parent_root"] != ac["root"] or len(hosts) != 1
                or _refs(service, "implements_to", "MS") != hosts):
            gaps.append(f"{operation} 宿主不符")
            continue
        scopes = {key: value for key, value in detail_pairs(service, "承担范围")
                  if key.startswith(capability + " ") and value}
        if not scopes:
            gaps.append(f"{operation} 承担范围待核实")
        scope = scopes.get(f"{capability} {clause}")
        if not scope:
            continue
        for key, api in sorted(rows.items()):
            if api["profile"].hierarchy != "API" or operation not in _refs(api, "implements_to", "AS"):
                continue
            if api["root"] != service["root"] or capability not in _entry_targets(
                    api, ac["root"], rows.get, require_all=False):
                gaps.append(f"{key} 宿主、分发条件或未匹配处理待核实")
                continue
            _, routes, fallback = entry_routes(api)
            entries.append(dict(api=key, operation=operation, scope=scope,
                                conditions=routes[operation], unmatched=fallback))
    if entries and not gaps:
        result["status"] = "PASS"
    elif not entries:
        gaps.append("未查到直接入口")
    return result


def _service(rows, service, use_case=None):
    sc = rows[service]
    if sc["profile"].hierarchy != "SC":
        raise ValueError(service)
    owners = [k for k, r in rows.items() if r["root"] == sc["root"]
              and r["profile"].hierarchy == "SYS"]
    if len(owners) != 1:
        raise ValueError(f"{service} 需唯一 SYS")
    contributions = _refs(sc, "implements_to", "DC") | _refs(sc, "implements_to", "TC")
    entries, uses = {}, []
    for key, row in rows.items():
        p = row["profile"]
        if p.hierarchy == "UC" and p.sc_ref == service and row["root"] == sc["root"]:
            uses.append(key)
        if p.hierarchy != "AC" or row["root"] != sc["root"]:
            continue
        if use_case and key not in _refs(rows[use_case], "uses_to", "AC"):
            continue
        if service in (_refs(row, "implements_to", "SC") | _refs(row, "supports_to", "SC")):
            entries[key] = []
    for api, item in rows.items():
        if item["profile"].hierarchy != "API" or item["parent_root"] != sc["root"]:
            continue
        if use_case is not None and use_case not in _refs(item, "maps_to", "UC"):
            continue
        for key in _entry_targets(item, sc["root"], rows.get, require_all=False):
            if key in entries:
                entries[key].append(api)
    for apis in entries.values():
        apis.sort()
    return dict(service=service, system=owners[0], uses=sorted(uses), entries=entries,
                contributions=sorted(contributions & rows.keys()))


def contributions(business, roots, dc, system):
    """从 DC 反查本系统 SC，仅按显式 uses_to 认定直接协作。"""
    rows = _catalog(business, roots)
    if rows[dc]["profile"].hierarchy != "DC" or rows[system]["profile"].hierarchy != "SYS":
        raise ValueError((dc, system))
    providers = {key for key, row in rows.items() if row["profile"].hierarchy == "SC"
                 and dc in _refs(row, "implements_to", "DC")}
    local = sorted(key for key in providers if rows[key]["root"] == rows[system]["root"])
    used = {target for key in local for target in _refs(rows[key], "uses_to", "SC")}
    partners = {}
    for key in sorted((used & providers) - set(local)):
        owner = _service(rows, key)["system"]
        partners.setdefault(owner, []).append(key)
    return dict(local=local, partners=partners)


def service_impact(business, roots, service):
    return _service(_catalog(business, roots), service)


def execution_impact(business, roots, entry):
    """从应用执行入口反查具备直接活动声明的业务用例。"""
    rows = _catalog(business, roots)
    if rows[entry]["profile"].hierarchy not in ("AC", "API"):
        raise ValueError(entry)
    result = set()
    for key, row in rows.items():
        if row["profile"].hierarchy != "SC":
            continue
        evidence = _service(rows, key)
        for uc in evidence["uses"]:
            routes = _service(rows, key, uc)["entries"]
            if not any(entry == ac or entry in apis for ac, apis in routes.items()):
                continue
            for act in _refs(rows[uc], "implements_to", "ACT") & rows.keys():
                if rows[act]["profile"].principal_dc in evidence["contributions"]:
                    result.add((key, uc, act))
    return sorted(result)
