"""v2 系统判断、授权和消息证据。"""
import json

from modules.knowledge.federation.roles_rules import query_review
from modules.knowledge.federation.system_delivery import _catalog, _parent, _refs, _service, _uc_product


def _require(rows, key, kind, root=None):
    row = rows.get(key)
    if not row or row["profile"].hierarchy != kind or (root and row["root"] != root):
        raise ValueError(f"{key} 缺少适用的 {kind} 主定义")
    return row


def trace_rules(business, roots, key, *, day=None, amount=None, scope=None):
    rows = _catalog(business, roots)
    return _trace_rules(business, rows, key, day, amount, scope)


def _trace_rules(business, rows, key, day, amount, scope, unknown=None):
    reverse = key.startswith("BR-")
    _require(rows, key, "BR" if reverse else "SR")
    policy = query_review([business], key, day, amount, scope) if day and reverse else None
    rules, procedures = {}, {}
    for identity, row in rows.items():
        p = row["profile"]
        if p.hierarchy == "ACT" and p.independent_rule == key:
            procedures[identity] = dict(role=p.responsible_role, actor=p.execution_actor,
                                        restriction=p.restrictions)
        if p.hierarchy != "SR":
            continue
        refs = _refs(row, "implements_to", "BR")
        if not (key in refs if reverse else key == identity):
            continue
        spec = json.loads(p.rule_statements or "{}")
        if not spec or set(spec["clauses"]) != refs:
            raise ValueError(f"{identity} 条款与 BR 不一致")
        for br in refs:
            _require(rows, br, "BR")
        uc = _require(rows, spec["uc"], "UC", row["root"])
        spec["product"] = _parent(rows, identity, "PD")
        if _uc_product(rows, spec["uc"]) != spec["product"]:
            raise ValueError(f"{identity} 与 UC 需归属同一 PD")
        service = uc["profile"].sc_ref
        _require(rows, service, "SC", row["root"])
        entries = _service(rows, service)["entries"]
        if not any(spec["entry"] in [ac, *apis] for ac, apis in entries.items()):
            if unknown is None or spec["entry"] in rows:
                raise ValueError(f"{identity} 执行位置未核实")
            unknown[spec["entry"]] = f"{identity} 执行位置未核实"
        hit = rules[identity] = spec
        if policy and policy["review_required"] is not None and spec["condition"] == "amount >= threshold":
            hit["deviation"] = (amount >= spec["threshold"]) != policy["review_required"]
    return dict(policy=policy, rules=rules, procedures=procedures)


def authorize(business, roots, system, role, function, operation, scope, actor, applicant):
    rows = _catalog(business, roots)
    sys = _require(rows, system, "SYS")
    _require(rows, role, "RR")
    uc = _require(rows, function, "UC", sys["root"])
    if uc["profile"].role != role or not actor or not applicant:
        return False
    grants = json.loads(sys["profile"].authorization_scope or "[]")
    matches = [g for g in grants if (g["role"], g["function"], g["operation"], g["scope"])
               == (role, function, operation, scope)]
    return bool(matches) and (actor != applicant or not any(g["forbid_self"] for g in matches))


def event_targets(world, system_root, entry):
    """从同一联邦快照核对应用归属，拒绝重复或无效入口。"""
    def unique(key, kind):
        matches = [r for r in world.records if r["id"] == key]
        if len(matches) == 1:
            row = matches[0]
            p = row["profile"]
            if row["valid"] and p and p.model_version == "v2" and p.hierarchy == kind:
                return row

    api = unique(entry, "API")
    if (not api or world.parents.get(api["root"]) != system_root
            or api["profile"].entry_type != "EVENT"):
        return []
    hosts = _refs(api, "implements_to", "MS")
    primary = _refs(api, "implements_to", "AS")
    if len(hosts) != 1 or len(primary) != 1:
        return []
    service = unique(next(iter(primary)), "AS")
    if not service or service["root"] != api["root"] or _refs(service, "implements_to", "MS") != hosts:
        return []
    targets = _refs(service, "implements_to", "AC")
    for key in targets:
        capability = unique(key, "AC")
        if (not capability or capability["root"] != system_root
                or _refs(capability, "implements_to", "MS") != hosts):
            return []
    return sorted(targets)
