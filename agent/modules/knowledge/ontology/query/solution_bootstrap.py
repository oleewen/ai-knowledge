"""企业库中按 BS 核对正式建库前置条件。"""
import re
from pathlib import Path

from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.edge_rules import ec_domain
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.knowledge.ontology.model.source import relation_records, whitelisted_files
from modules.knowledge.ontology.model.solution import (
    assignments, domain_summary, prerequisites, stages_by_id, valid_assignment,
)
from .business_solution import resolve_ec_responsibilities


def _catalog(root):
    records = {}
    for path in whitelisted_files(root):
        text = path.read_text(encoding="utf-8")
        match = frontmatter.FRONTMATTER_RE.match(text)
        if not match:
            continue
        meta = frontmatter.parse(match[1]).get("ontology", {})
        if not meta or (meta.get("model_version") != "v2" and not (
                "model_version" not in meta and meta.get("hierarchy") in ("BD", "BSD-L1", "EC"))):
            continue
        eid = meta["id"]
        if eid in records:
            raise ValueError(f"{eid} 多个主定义")
        if meta["hierarchy"] == "EC" or meta["hierarchy"].startswith("BSD-"):
            meta["edges"] = relation_records(text[match.end():])
        records[eid] = meta
    return records


def check(enterprise, identity):
    """只核实当前方案的企业定义，未建库的其他方案无需就绪。"""
    config = Path(enterprise) / ".docsconfig" if enterprise else None
    if not config or not config.is_file() or not re.search(
            r"""(?m)^KNOWLEDGE_TYPE\s*=\s*["']?enterprise["']?\s*$""", config.read_text()):
        return {"id": identity, "status": "FAIL", "missing": ["缺少企业库"]}
    records = _catalog(enterprise)
    bs = records.get(identity)
    if not bs or bs["hierarchy"] != "BS":
        return {"id": identity, "status": "FAIL", "missing": [f"缺少 BS {identity}"]}
    try:
        parse_ontology_profile({"ontology": bs})
        missing = prerequisites(bs, records)
        rows = assignments(bs)
    except ValueError as exc:
        return {"id": identity, "status": "FAIL", "missing": [str(exc)]}
    return {"id": identity, "status": "FAIL" if missing else "PASS", "missing": missing,
            "domains": domain_summary(rows, records),
            "allocations": rows, "participating_bus": bs.get("applies_to_bu", []),
            "shared_without_bu_allowed": not bs.get("applies_to_bu") and not missing,
            "library": bs.get("library_binding") or bs.get("library_id"),
            "responsibility_org": bs.get("responsibility_org") or bs.get("responsible_org")}


def responsibility(enterprise, ec, stream, stage):
    """按价值流宿主、阶段和服务范围反查 EC 承担方。"""
    records = _catalog(enterprise)
    key = f"{stream}#{stage}"
    source = stages_by_id({stream: records[stream]})[key]
    scope = source.get("service_scope")
    if not scope or ec not in source.get("required_ec", []):
        raise ValueError(f"{key} 缺少服务范围或未要求 {ec}")
    rows = [dict(row, bs=eid) for eid, bs in records.items() if bs["hierarchy"] == "BS"
            for row in assignments(bs) if valid_assignment(row)
            and ec_domain(row["ec"], records)
            and row["scope"] == scope and row.get("vss", key) == key]
    result = resolve_ec_responsibilities(rows, ec, service_scope=scope)
    if len(result["primary"]) > 1:
        result.update(status="UNVERIFIED", unknown_scope_candidates=result["primary"],
                      primary=[], gaps=[f"{ec} 主责范围冲突，请核实 VSS {key}"])
    result["vss"] = key
    return result
