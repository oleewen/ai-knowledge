"""逐断言保留证据，区分失败、未执行和无法判定。"""
from ..packaging import identity, version


def evaluate(skill, release, assertions):
    key = identity("skill", skill)
    version(release)
    priority = ("fail", "not-run", "inconclusive", "pass")
    rows = []
    for item in assertions:
        state = str(item.get("status")).lower().replace("_", "-")
        if state not in priority:
            raise ValueError(f"unknown assertion state: {state}")
        evidence = item.get("evidence")
        if state == "pass" and (not isinstance(evidence, str) or not evidence.strip()):
            state = "inconclusive"
        rows.append({**item, "status": state})
    states = {row["status"] for row in rows}
    status = next((s for s in priority if s in states), "not-run")
    return {"identity": key, "version": release, "status": status, "assertions": rows}
