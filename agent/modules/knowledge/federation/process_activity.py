"""按场景重放 v2 业务路径，从实际承接反查活动。"""
from modules.knowledge.federation.roles_rules import _records
from modules.knowledge.ontology.model.process_activity import routes, walk


def _catalog(root):
    return _records([root], {"SCN", "BP", "ACT", "RR", "BO", "DC", "BR", "PD"})


def impact(root, ref, mode):
    matches = []
    records = _catalog(root)
    for key, row in records.items():
        if row["hierarchy"] != "SCN" or not ("alternatives" in row or "composition" in row):
            continue
        choices, sequence = routes(row)
        if choices and mode not in choices:
            continue
        for position, step in walk(records, sequence or [choices[mode]], mode).items():
            if step["kind"] != "execute":
                continue
            action = step["object_actions"]
            refs = [step["act"], step["independent_rule"], action["bo"], *step["selected_pd"]]
            if "transition" in action:
                refs.append(f"{action['bo']}#{action['transition']}")
            if ref in refs:
                matches.append((key, position, step["act"], step["independent_rule"]))
    return matches


def replay(root, scenario, mode):
    records = _catalog(root)
    choices, sequence = routes(records[scenario])
    if choices and mode not in choices:
        raise ValueError(f"{scenario} 无适用流程 {mode}")
    route = sequence or [choices[mode]]
    return {"scenario": records[scenario], "route": route, "steps": walk(records, route, mode)}
