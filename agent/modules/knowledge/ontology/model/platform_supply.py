"""Validation for v2 product declarations and runtime selections."""
import json
import re


POLICY_FIELDS = ("platform_admission", "platform_recommendation",
                 "platform_retirement", "platform_exceptions")

SERVICE_FIELDS = (
    "service_catalog", "service_access", "service_constraints", "compatibility",
    "service_level", "exit_conditions", "platform_owner", "platform_scope",
    "platform_restrictions", "platform_lifecycle",
)


def _reference(value, kinds):
    return (isinstance(value, str) and value.partition("-")[0] in kinds
            and re.fullmatch(r"[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*", value))


def validate(row, contract):
    if row["hierarchy"] == "TC":
        if "platform_exceptions" in row and not isinstance(row["platform_exceptions"], list):
            raise ValueError("platform_exceptions 需要数组")
        return
    if set(POLICY_FIELDS).intersection(row):
        raise ValueError("准入、推荐、淘汰和例外由企业 TC 维护")
    if row["hierarchy"] == "PD":
        if "service_catalog" in row or "supply_mode" in row:
            raise ValueError("技术供给请迁入 PL 服务条目")
        return
    if row["hierarchy"] == "PL":
        refs = {"capability_refs": {"DC", "TC"}, "consumer_refs": {"PL", "TC"}}
        if "supply_mode" in row and row["supply_mode"] not in contract["supply_modes"]:
            raise ValueError("supply_mode 获取方式无效")
        catalog = row.get("service_catalog", [])
        if (not isinstance(catalog, list) or not all(isinstance(v, str) and re.fullmatch(r"[\w.-]+", v) for v in catalog)
                or len(set(catalog)) != len(catalog)):
            raise ValueError("service_catalog 需要唯一服务标识")
        if "evidence_refs" in row:
            _proofs(row["evidence_refs"], contract)
    else:
        services = row.get("platform_service_refs", [])
        if not isinstance(services, list) or not all(
                isinstance(v, str) and re.fullmatch(r"PL-[\w-]+#[\w.-]+", v) for v in services):
            raise ValueError("platform_service_refs 必须使用 PL-ID#服务标识")
        refs = {"product_refs": {"PL"}, "capability_refs": {"TC"}}
    for key, kinds in refs.items():
        values = row.get(key, [])
        if not isinstance(values, list) or not all(_reference(v, kinds) for v in values):
            raise ValueError(f"{key} 只接受 {sorted(kinds)} 标识数组")


def _proofs(raw, contract):
    try:
        proofs = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("evidence_refs 需要 JSON 数组") from exc
    if not isinstance(proofs, list):
        raise ValueError("evidence_refs 需要 JSON 数组")
    for proof in proofs:
        if not isinstance(proof, dict) or proof.get("kind") not in contract["external_evidence_levels"]:
            raise ValueError("evidence_refs 凭证类型无效")
        fields = ("ref", "scope") if proof["kind"] in contract["usage_evidence"] else ("ref",)
        for key in fields:
            if not isinstance(proof.get(key), str) or not proof[key].strip():
                raise ValueError(f"evidence_refs 缺少 {key}")
