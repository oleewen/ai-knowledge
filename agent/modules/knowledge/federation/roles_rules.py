"""Business permissions and policies in explicitly selected business libraries."""
from modules.knowledge.ontology.model.roles_rules import calendar_day, review_periods

from modules.knowledge.ontology.query.business_solution import rule_applies
from modules.knowledge.federation.links import config_values
from modules.knowledge.instance.document.markdown import iter_bundle_markdown_files
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile


def _records(roots, types):
    records = {}
    for root in roots:
        if config_values(root.parent / ".docsconfig").get("KNOWLEDGE_TYPE") != "business":
            raise ValueError(f"需要业务库 {root}")
        for path in iter_bundle_markdown_files(root / "knowledge"):
            match = frontmatter.FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
            if not match:
                continue
            meta = frontmatter.parse(match[1]).get("ontology")
            if not isinstance(meta, dict) or meta.get("model_version") != "v2":
                continue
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
    return {**row, "consumers": consumers, "review_required": amount >= row["threshold"]}
