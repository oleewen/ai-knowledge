"""按 v2 场景汇总五视角及端到端质量证据。"""
import json
import math

from modules.knowledge.federation.process_activity import replay
from modules.knowledge.federation.roles_rules import _records
from modules.knowledge.ontology.query.business_solution import perspective_coverage


def _state(name, fact):
    proof = {key for key, value in fact.items() if isinstance(value, str) and value.strip()}
    if proof == {"exempt"}:
        return "有据不适用"
    evidence = {frozenset(["covered"]): "covered", frozenset(["gap"]): "planned",
                frozenset(["covered", "gap"]): "partial"}.get(frozenset(proof))
    return perspective_coverage(evidence={name: evidence})["states"][name]["state"]


def _responsibility(topic, steps):
    summary = dict(accepted=[], gaps=[], unknown=[])
    targets = {}
    for key, row in topic.get("targets", {}).items():
        proof = {k for k in ("fulfilled", "gap", "exempt")
                 if isinstance(row.get(k), str) and row[k].strip()}
        if proof == {"exempt"}:
            targets[key] = "无需承接"
        elif not proof or "exempt" in proof:
            targets[key] = "待核实"
            summary["unknown"].append(key)
        else:
            if "fulfilled" in proof:
                summary["accepted"].append(key)
            if "gap" in proof:
                summary["gaps"].append(key)
            targets[key] = "部分承接" if len(proof) == 2 else "已承接" if "fulfilled" in proof else "未承接"
    if not targets:
        state = "已承接" if steps else "待核实"
    elif summary["gaps"]:
        state = "部分承接" if summary["accepted"] else "未承接"
    elif summary["unknown"]:
        state = "待核实"
    else:
        state = "已承接" if summary["accepted"] else "无需承接"
    return state, targets, summary


def perspectives(root, scenario, mode):
    flow = replay(root, scenario, mode)
    topic = json.loads(flow["scenario"].get("quality_requirements", "{}"))
    facts = topic.get("perspectives", {})
    steps = {key: row for key, row in flow["steps"].items() if row["kind"] == "execute"}
    objects = _records([root], {"BO"})
    used = {row["object_actions"]["bo"] for row in steps.values()}
    states = {name: _state(name, facts.get(name, {})) for name in perspective_coverage()["states"]}
    applicable = set(states.values()) - {"有据不适用"}
    knowledge = "待核实"
    if applicable == {"已覆盖"}:
        knowledge = "已覆盖"
    elif applicable == {"待建设"}:
        knowledge = "待建设"
    elif "待核实" not in applicable and applicable:
        knowledge = "部分覆盖"
    manual = steps and all(row["mode"] == "manual" and not row["selected_pd"]
                           and row["digital_limit"] == "仅人工" for row in steps.values())
    responsibility, targets, summary = _responsibility(topic, steps)
    return {
        "states": states, "basis": facts, "knowledge": knowledge,
        "products": _records([root], {"PD"}), "execution": steps,
        "dictionary": {key: json.loads(objects[key].get("attributes", "[]")) for key in used},
        "owners": {key: objects[key].get("owner_org") for key in used},
        "digital": sum(bool(row["selected_pd"]) for row in steps.values()),
        "system": "无需承接" if manual else "待核实",
        "responsibility": responsibility, "targets": targets, "summary": summary,
    }


def quality(root, ref, *, consumers=(), at=None):
    """按 SCN#局部标识反查系统分担，仅使用业务端到端实测。"""
    from modules.knowledge.federation.topology import for_bundle
    from modules.knowledge.ontology.query.business_solution import nfr_assess

    host, _, local = ref.partition("#")
    topic = json.loads(_records([root], {"SCN"})[host]["quality_requirements"])
    matches = [item for item in topic["nfr"] if item["local_id"] == local]
    if len(matches) != 1 or not local:
        raise ValueError(f"{ref} 缺少唯一质量要求")
    req = matches[0]
    for field in ("condition", "start", "end", "measure", "basis"):
        if not isinstance(req.get(field), str) or not req[field].strip():
            raise ValueError(f"{ref} 缺少 {field}")
    parts = req.get("parts")
    if not isinstance(parts, list) or not parts or not all(isinstance(x, str) and x.strip() for x in parts):
        raise ValueError(f"{ref} 缺少责任分工")
    for value in (req.get("target"), req.get("measured", 0)):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{ref} 目标和实测须为非负有限数值")
    world = for_bundle(root, consumers=consumers)
    shares = []
    seen = set()
    for row in world.records:
        profile = row["profile"]
        if not (row["valid"] and row["layer"] == "system" and profile
                and profile.model_version == "v2" and profile.hierarchy == "SYS"):
            continue
        if profile.id in seen:
            raise ValueError(f"{profile.id} 多个主定义")
        seen.add(profile.id)
        raw = profile.quality_requirements or ""
        if not raw.lstrip().startswith("{"):
            continue
        for share in json.loads(raw).get("shares", []):
            if share["ref"] == ref and share["part"] in req["parts"]:
                shares.append(dict(share, system=profile.id))
    proof = req.get("end_to_end_evidence")
    measured = req.get("measured") if isinstance(proof, str) and proof.strip() else None
    exception = req.get("exception") or {}
    approved = at and exception.get("approved") and exception.get("valid_from") and exception.get("valid_until")
    result = nfr_assess(dict(req, id=ref), shares, measured=measured, at=at,
                        exception=exception if approved else None)
    missing = set(req["parts"]) - {row["part"] for row in shares}
    if missing:
        result["responsibility_coverage"] = "待核实"
    return dict(result, missing=sorted(missing), definition=req)
