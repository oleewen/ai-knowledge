"""四层联邦 v2 场景验收与政策变更影响。"""
import json

from modules.knowledge.federation.perspectives_quality import perspectives, quality
from modules.knowledge.federation.roles_rules import _records, calendar_day
from modules.knowledge.ontology.query.business_solution import conformity_assess


def _scope(root, consumers, baseline):
    from modules.knowledge.federation.topology import for_bundle

    if not baseline.strip():
        raise ValueError("缺少基线")
    world = for_bundle(root, consumers=consumers)
    missing = world.consumer_roots - world.readable
    sources = world.consumer_roots | world.readable
    return (sorted(world.consumer_roots - missing - {world.root}),
            dict(source_libraries=sorted(map(str, sources)), read_coverage=sorted(map(str, world.readable)),
                 unknown_boundaries={str(path): "联邦库不可读" for path in missing}))


def assess(root, scenario, mode, *, baseline, day, scope, consumers=()):
    calendar_day(day, "day")
    consumers, coverage = _scope(root, consumers, baseline)
    view = perspectives(root, scenario, mode)
    result = dict(baseline=baseline, day=day, scope=scope, scenario=scenario, mode=mode,
                  knowledge_completeness=view["knowledge"], responsibility_coverage=view["responsibility"],
                  digital_coverage=view["digital"], system=view["system"], conformity="待核实")
    topic = json.loads(_records([root], {"SCN"})[scenario].get("quality_requirements", "{}"))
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
    result.update(targets=targets, summary=summary)
    result.update(coverage)
    requirements, unknown = {}, result["unknown_boundaries"]
    for req in topic.get("nfr", []):
        ref = scenario + "#" + req["local_id"]
        row = quality(root, ref, consumers=consumers)
        if row["conformity"] == "待核实":
            unknown[ref] = row["basis"]
        elif row["conformity"] == "不符合":
            exc = req.get("exception") or {}
            if (exc.get("approved") is True and isinstance(exc.get("scope"), dict)
                    and isinstance(scope, dict) and exc["scope"]
                    and all(k.strip() and v is not None and str(v).strip() for k, v in exc["scope"].items())
                    and exc.get("valid_from") and exc.get("valid_until")):
                for key in ("valid_from", "valid_until"):
                    calendar_day(exc[key], key)
                decision = conformity_assess(req, {"satisfied": False}, at=day, scope=scope, exception=exc)
                row.update(conformity=decision["status"], basis=decision["reason"],
                           expired=decision.get("expired", False), exception=exc)
        requirements[ref] = row
    states = {row["conformity"] for row in requirements.values()}
    if states:
        result["conformity"] = next(s for s in ("不符合", "待核实", "例外符合", "符合") if s in states)
    result.update(requirements=requirements, unknown_boundaries=unknown)
    return result


def impact(root, consumers, rule, *, baseline, day, amount, scope):
    """在一个检索基线内，按稳定身份合并规则、授权和消费者证据。"""
    from collections import defaultdict
    from modules.knowledge.federation.system_controls import _trace_rules
    from modules.knowledge.federation.system_delivery import _catalog

    consumers, coverage = _scope(root, consumers, baseline)
    rows = _catalog(root, consumers)
    trace = _trace_rules(root, rows, rule, day, amount, scope, coverage["unknown_boundaries"])
    hits = {}

    def include(key):
        return hits.setdefault(key, dict(status="unverified"))

    for key, procedure in trace["procedures"].items():
        include(key).update(procedure)
        if procedure["role"]:
            include(procedure["role"])
    functions = set()
    for key, spec in trace["rules"].items():
        hit = include(key)
        hit.update(rule=spec)
        if spec.get("deviation"):
            hit.update(status="modify", basis="生效政策与系统复核判断不同")
        functions.add(spec["uc"])
        for target in ("fr", "uc", "entry"):
            include(spec[target])

    edges = defaultdict(list)
    for key, row in rows.items():
        profile = row["profile"]
        if profile.hierarchy != "SYS":
            continue
        for grant in json.loads(profile.authorization_scope or "[]"):
            uc = grant["function"]
            if (uc in functions and rows[uc]["root"] == row["root"]
                    and grant["role"] == rows[uc]["profile"].role):
                include(grant["role"])
                include(key).setdefault("permissions", []).append(grant)
        raw = profile.quality_requirements or ""
        if not raw.lstrip().startswith("{"):
            continue
        for review in json.loads(raw).get("impact_reviews", []):
            if review["baseline"] == baseline and review["scope"] == scope:
                edges[review["source"]].append((key, review))

    pending = [rule, *hits]
    seen = set()
    decisions = defaultdict(set)
    while pending:
        source = pending.pop()
        if source in seen:
            continue
        seen.add(source)
        for system, review in edges[source]:
            key = review["consumer"]
            if key == rule:
                continue
            hit = include(key)
            hit.setdefault("reviews", []).append(dict(review, system=system))
            if key not in rows:
                continue
            pending.append(key)
            if (rows[key]["root"] == rows[system]["root"] and review.get("basis", "").strip()
                    and review["status"] in ("modify", "verify_only", "no_impact", "unverified")):
                decisions[key].add(review["status"])
    for key, statuses in decisions.items():
        if hits[key]["status"] != "modify" and len(statuses) == 1:
            hits[key]["status"] = next(iter(statuses))
    differences = {}
    for key, spec in trace["rules"].items():
        if spec.get("deviation"):
            differences[key] = dict(actual=amount >= spec["threshold"], required=trace["policy"]["review_required"],
                                    owner=spec.get("owner"), decision=spec.get("decision"),
                                    evidence=spec.get("evidence"), scope=scope, day=day)
    result = dict(baseline=baseline, consumers=hits, policy=trace["policy"], rule=rule,
                  day=day, amount=amount, scope=scope, differences=differences, **coverage)
    return result
