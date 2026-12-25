"""Business permissions and policies in explicitly selected business libraries."""
from modules.knowledge.ontology.model.roles_rules import calendar_day, review_periods

from modules.knowledge.ontology.query.business_solution import rule_applies
from modules.knowledge.federation.links import config_values
from modules.knowledge.federation._markdown import iter_v2_entities
from modules.knowledge.ontology.model.profile import parse_ontology_profile


def _records(roots, types):
    records = {}
    for root in roots:
        if config_values(root.parent / ".docsconfig").get("KNOWLEDGE_TYPE") != "business":
            raise ValueError(f"需要业务库 {root}")
        for path, meta, _ in iter_v2_entities(root):
            if meta.get("hierarchy") not in types:
                continue
            profile = parse_ontology_profile({"ontology": meta})
            if profile.id in records:
                raise ValueError(f"{profile.id} 多个主定义 {path}")
            records[profile.id] = meta
    return records


def query_role(root, role):
    records = _records([root], {"RR", "ACT"})
    rr = records[role]
    if rr["hierarchy"] != "RR":
        raise ValueError(f"{role} 不是职责角色")
    return {"permissions": {key: rr[key] for key in ("authority", "operation_scope", "data_scope")},
            "executors": {key: row.get("execution_actor") for key, row in records.items()
                          if row["hierarchy"] == "ACT" and row.get("responsible_role") == role}}


def query_review(roots, rule, day, amount, scope):
    calendar_day(day, "day")
    if type(amount) is not int or amount < 0:
        raise ValueError("申请金额必须为非负整数元")
    records = _records(roots, {"BR", "ACT"})
    br = records[rule]
    if br.get("policy") != "amount_review":
        raise ValueError(f"{rule} 不属于金额复核政策")
    consumers = {key: {"role": value.get("responsible_role"), "restriction": value.get("restrictions")}
                 for key, value in records.items()
                 if value["hierarchy"] == "ACT" and value.get("independent_rule") == rule}
    matches = [row for row in review_periods(br.get("rule_statements"))
               if row.get("approved") is True and rule_applies(row, at=day, scope=scope)["matches"]]
    if not matches or any(not row["applicable_scope"].keys() <= scope.keys() for row in matches):
        return {"status": "UNVERIFIED" if matches else "NOT_APPLICABLE",
                "review_required": None, "consumers": consumers}
    if len(matches) > 1:
        raise ValueError(f"{rule} 生效政策冲突")
    row, = matches
    for exception in row.get("exceptions", []):
        if not exception["approved"] or not rule_applies(exception, at=day, scope=scope)["matches"]:
            continue
        if not exception["applicable_scope"].keys() <= scope.keys():
            return dict(status="UNVERIFIED", review_required=None, consumers=consumers)
        return dict(status="EXEMPT", exception=exception, review_required=False, consumers=consumers)
    return {**row, "consumers": consumers, "review_required": amount >= row["threshold"]}
