"""四层联邦 v2 场景验收与政策变更影响。"""
import json

from modules.knowledge.federation.perspectives_quality import perspectives, quality
from modules.knowledge.federation.roles_rules import _records, calendar_day
from modules.knowledge.ontology.query.business_solution import conformity_assess, conformity_summary, coverage_assessment


def _scope(root, consumers, baseline, visible_roots=None):
    from modules.knowledge.federation.topology import for_bundle

    if not baseline.strip():
        raise ValueError("缺少基线")
    world = for_bundle(root, consumers=consumers, visible_roots=visible_roots)
    missing = world.consumer_roots - world.readable
    sources = world.consumer_roots | world.readable
    return (world,
            dict(source_libraries=sorted(map(str, sources)), read_coverage=sorted(map(str, world.readable)),
                 unknown_boundaries={str(path): "联邦库不可读" for path in missing}))


def assess(root, scenario, mode, *, baseline, day, scope, consumers=()):
    calendar_day(day, "day")
    world, coverage = _scope(root, consumers, baseline)
    consumers = sorted((world.consumer_roots & world.readable) - {world.root})
    view = perspectives(root, scenario, mode)
    result = dict(baseline=baseline, day=day, scope=scope, scenario=scenario, mode=mode,
                  system=view["system"])
    topic = json.loads(_records([root], {"SCN"})[scenario].get("quality_requirements", "{}"))
    result.update(coverage_assessment(
        knowledge=view["knowledge"], responsibility=view["responsibility"], digital=view["digital"],
        target_attainment=topic.get("target_attainment", "待核实"),
        governance_progress=topic.get("governance_progress", "待核实")))
    result.update(targets=view["targets"], summary=view["summary"])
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
    result["conformity_summary"] = conformity_summary(list(requirements.values()))
    result.update(requirements=requirements, unknown_boundaries=unknown)
    return result


def impact(root, consumers, rule, *, baseline, day, amount, scope, visible_roots=None):
    """在一个检索基线内，按稳定身份合并规则、授权和消费者证据。"""
    from collections import defaultdict
    from modules.knowledge.federation.system_controls import _trace_rules
    from modules.knowledge.federation.system_delivery import _catalog_rows

    world, coverage = _scope(root, consumers, baseline, visible_roots)
    if world.restricted:
        coverage["unknown_boundaries"]["restricted"] = "仅覆盖可见库，受限范围的影响待核实"
    rows = _catalog_rows(world)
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
        hidden_entry = world.restricted and spec["entry"] not in rows
        if hidden_entry:
            coverage["unknown_boundaries"].pop(spec["entry"], None)
            hit.update(rule={k: v for k, v in spec.items() if k != "entry"})
        else:
            hit.update(rule=spec)
            include(spec["entry"])
        if spec.get("deviation"):
            hit.update(status="modify", basis="生效政策与系统复核判断不同")
        functions.add(spec["uc"])
        include(spec["uc"])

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
            if key == rule or (world.restricted and key not in rows):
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
