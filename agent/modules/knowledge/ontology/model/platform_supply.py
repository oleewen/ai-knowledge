"""Validation for v2 product declarations and runtime selections."""
import json
import re


SERVICE_FIELDS = (
    "service_catalog", "service_access", "service_constraints", "compatibility",
    "service_level", "exit_conditions", "platform_owner", "platform_scope",
    "platform_admission", "platform_recommendation", "platform_restrictions",
    "platform_retirement", "platform_exceptions", "platform_lifecycle",
)


def _reference(value, kinds):
    return (isinstance(value, str) and value.partition("-")[0] in kinds
            and re.fullmatch(r"[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*", value))


def validate(row, contract):
    if row["hierarchy"] == "PD":
        refs = {"capability_refs": {"DC", "TC"}, "consumer_refs": {"PD", "TC"}}
        if row.keys() & (refs.keys() | set(SERVICE_FIELDS) | {"main_definition_bs", "supply_mode", "provider", "evidence_refs"}):
            if not _reference(row.get("main_definition_bs"), {contract["pd_owned_by"]}):
                raise ValueError("main_definition_bs 必须为唯一 BS")
        if "supply_mode" in row and row["supply_mode"] not in contract["supply_modes"]:
            raise ValueError("supply_mode 获取方式无效")
        catalog = row.get("service_catalog", [])
        if (not isinstance(catalog, list) or not all(isinstance(v, str) and v.strip() for v in catalog)
                or len(set(catalog)) != len(catalog)):
            raise ValueError("service_catalog 需要唯一服务标识")
        if "evidence_refs" in row:
            _proofs(row["evidence_refs"], contract)
    else:
        refs = {"product_refs": {"PD"}, "capability_refs": {"TC"}}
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
