"""Rebuild read-only review material from published tickets and Git."""
import hashlib
import json
import sys
from pathlib import Path

from .evidence_core.requirements import _requirements
from .recovery.baseline import git
from .tickets import Snapshot
from .verify import ancestor, names, verify
from .workspace import resolve_feature, snapshot


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def review_basis(feature, root, base, candidate, *, issue=None, before=None):
    """Use P and the pre-landing head for one ticket, A for the whole candidate."""
    view = Snapshot(feature)
    if issue is None:
        if before is not None:
            raise ValueError("整体审查须从实施起点开始")
        before = base
        keys = [view.get(p).header["id"] for p in sorted((feature / "issues").glob("*.md"))]
    else:
        keys = [issue]
    if (not keys or not ancestor(root, candidate, candidate)
            or not ancestor(root, before, candidate) or not ancestor(root, base, before)):
        raise ValueError("审查版本或来源不符")
    design, requirements, shared = {}, {}, {}
    for key in keys:
        ticket = view.get(view.resolve(key))
        claim = ticket.header.get("claim")
        if issue and claim and claim["base"] != base:
            raise ValueError("审查起点与认领不一致")
        metadata = ticket.snapshot or {}
        if "behaviors" in metadata:
            for name, revision in metadata["shared"].items():
                ref = (metadata["source"], metadata["version"], name)
                if shared.setdefault(ref, revision) != revision:
                    raise ValueError(f"同版设计的共享约束 {name} 跨票不一致")
        design[key] = ticket.requirements
        requirements[key] = _requirements(view, key)[0]
    history = git(root, "rev-list", "--parents", "--reverse", "--topo-order",
                  f"{base}..{candidate}").splitlines()
    parents = {sha: refs for sha, *refs in (line.split() for line in history)}
    commits = list(parents)
    merges = {sha: refs for sha, refs in parents.items() if len(refs) > 1}
    landed = git(root, "rev-list", "--reverse", "--topo-order", f"{before}..{candidate}").splitlines()
    net = git(root, "diff", "--no-renames", "--name-only", "-z", before, candidate).split("\0")[:-1]
    units = ["file:" + path for path in net] + ["commit:" + sha for sha in commits]
    units.extend("merge:" + sha for sha in merges)
    units.extend("ticket:" + key for key in keys)
    if issue is None and len(keys) > 1:
        units.append("cross-ticket")
    facts = dict(units=units, base=base, candidate=candidate, before=before, issue=issue,
                 design=design, merges=merges,
                 requirements=requirements, commits=commits, landed=landed, net=net)
    if issue is None:
        facts["documents"] = {name: stamp[2] for name in ("spec.md", "design.md")
                              if (stamp := snapshot(feature / name))}
    return dict(facts, digest=_digest(facts))


def _reusable(feature, root, basis, reuse):
    """Only carry explicitly bounded, unchanged Git units across a known repair."""
    previous = reuse["previous"]
    if (not names([reuse["reason"]]) or not names(reuse["affected"])
            or not ancestor(root, previous, basis["candidate"]) or previous == basis["candidate"]):
        raise ValueError("复审影响不明，须全量审查")
    issue = basis["issue"]
    old = review_basis(feature, root, basis["base"], previous, issue=issue,
                       before=basis["before"] if issue else None)
    changed = git(root, "diff", "--no-renames", "--name-only", "-z",
                  previous, basis["candidate"]).split("\0")[:-1]
    stale = set(reuse["affected"]) | {"file:" + path for path in changed}
    return old["digest"], {unit for unit in old["units"]
                           if unit.startswith(("file:", "commit:")) and unit not in stale}


def excluded_reviewers(plan):
    high = plan["high_risk"]
    workers = plan["implementers"]
    verifier, main = plan["verifier"], plan["main"]
    if (type(high) is not bool or not names(workers) or not workers
            or not names([main, verifier]) or (high and verifier in [main, *workers])):
        raise ValueError("审查风险或身份不明")
    return {main, verifier, *workers}


def _audit(feature, root, candidate, plan, reports, *, issue=None):
    tickets = plan["tickets"]
    high = plan["high_risk"]
    excluded = excluded_reviewers(plan)
    ticket_reviewers = set()
    pending = {True: [], False: []}
    combined = issue is None and len(tickets) == 1 and "overall" not in reports
    if combined:
        issue = next(iter(tickets))
        source = tickets[issue]
        if (source["before"] != plan["base"] or source["base"] != plan["base"]
                or source["candidate"] != candidate or plan["interfaces"] != []
                or len(list((feature / "issues").glob("*.md"))) != 1):
            raise ValueError("单票合并审查范围不一致")
    scopes = [issue] if issue else [*tickets, "overall"]
    if not isinstance(reports, dict) or reports.keys() - set(scopes):
        raise ValueError("审查范围不符")
    for key in scopes:
        whole = key == "overall"
        if whole:
            excluded.update(ticket_reviewers)
            basis = review_basis(feature, root, plan["base"], candidate)
            if basis["design"].keys() != tickets.keys() or not names(plan["interfaces"]):
                raise ValueError("整体审查范围不完整")
        else:
            source = tickets[key]
            if not ancestor(root, source["candidate"], candidate):
                raise ValueError("审查合入版本不符")
            basis = review_basis(feature, root, source["base"], source["candidate"],
                                 issue=key, before=source["before"])
        risk = high if whole or combined else source.get("high_risk", high)
        if type(risk) is not bool or (risk and not high):
            raise ValueError("审查风险标记冲突")
        required = set(basis["units"])
        if whole:
            required.update("interface:" + name for name in plan["interfaces"])
        allowed = {basis["digest"]: required}
        source_plan = plan if whole else source
        if "reuse" in source_plan:
            digest, valid = _reusable(feature, root, basis, source_plan["reuse"])
            allowed[digest] = valid & required
        covered = {"standards": set(), "behavior": set()}
        reviewers = {axis: set() for axis in covered}
        rows = reports.get(key, [])
        if not isinstance(rows, list):
            raise ValueError("缺少审查结论列表")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("审查记录应为对象")
            axis, who = row["axis"], row["reviewer"]
            if (axis not in covered or not names([who, row["result"]]) or who in excluded
                    or not names(row["units"])
                    or not row["units"] or not set(row["units"]) <= allowed.get(row["basis"], set())):
                raise ValueError(f"{key} 审查身份、依据或覆盖不符")
            if row["findings"] != [] or row["gaps"] != [] or row["verdict"] != "pass":
                raise ValueError(f"{key} 审查阻断未解除")
            covered[axis].update(row["units"])
            reviewers[axis].add(who)
        if risk and reviewers["standards"] & reviewers["behavior"]:
            raise ValueError(f"{key} 高风险双轴须隔离")
        for axis, units in covered.items():
            if required - units:
                pending[risk].append(f"{key} {axis} 待审 {sorted(required - units)}")
        if not whole:
            # Overall reviewers must be independent of every ticket reviewer.
            ticket_reviewers.update(*reviewers.values())
    return pending[True], pending[False]


def reviewed_verify(feature, root, data, plan, reports):
    """Derive the verification gate from independent reviews, ignoring caller summaries."""
    try:
        if (data["base"] != plan["base"] or data["integrated"] != {
                k: v["candidate"] for k, v in plan["tickets"].items()}):
            raise ValueError("验证和审查候选范围不符")
        urgent, routine = _audit(feature, root, data["candidate"], plan, reports)
        high = plan["high_risk"]
        reviews = dict(candidate=data["candidate"], gaps=urgent + routine,
                       high=("pending" if urgent else "passed") if high else "not_applicable",
                       regular="pending" if routine else "passed")
        return verify(root, dict(data, reviews=reviews))
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
        return dict(ok=False, accepted=False, phase="blocked", gaps=[str(exc)])


def reconcile(view, context, records, overall=None):
    """Check ticket Evidence and the separate final report against live inputs."""
    # Archived continuations have no live context. Review markers still require a plan.
    if context is None:
        context = {}
    if ("review_plan" not in context and not any(
            "review" in record or "behaviors" in (view.get(view.resolve(key)).snapshot or {})
            for key, record in records.items()) and (overall is None or "review" not in overall)):
        return
    try:
        plan = context["review_plan"]
        for field in ("main", "implementers", "verifier", "high_risk"):
            if plan[field] != context[field]:
                raise ValueError("审查身份或风险与验收现场不一致")
        reports = {key: record["review"] for key, record in records.items()}
        issue = next(iter(records))
        if overall is not None:
            if len(records) == 1 and set(plan["tickets"]) != set(records):
                raise ValueError("单票合并审查范围不一致")
            # Only inline acceptance passes the ticket record itself as the final report.
            if len(records) > 1 or overall is not records[issue]:
                reports["overall"] = overall["review"]
            issue = None
        urgent, routine = _audit(view.feature, context["workspace"], context["version"],
                                 plan, reports, issue=issue)
        if urgent or routine:
            raise ValueError("；".join(urgent + routine))
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"审查依据不完整 {exc}") from exc


def command(args):
    from .dispatch import unique_fields

    root = Path.cwd()
    feature = resolve_feature(root, explicit=args.feature)
    data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    if not isinstance(data, dict):
        raise ValueError("须提供审查对象")
    if args.verify:
        if set(data) != {"verification", "plan", "reports"}:
            raise ValueError("须提供验证输入、审查计划及独立结论")
        return reviewed_verify(feature, root, data["verification"], data["plan"], data["reports"])
    if (not {"base", "candidate"} <= data.keys() <= {"base", "candidate", "issue", "before"}
            or (data.get("issue") is not None and not names([data["issue"]]))):
        raise ValueError("审查依据输入无效")
    return dict(ok=True, basis=review_basis(feature, root, **data))
