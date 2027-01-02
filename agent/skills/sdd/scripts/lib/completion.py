"""Coordinator-only resolution against a trusted, freshly queried evidence bundle."""
import json
from copy import deepcopy
from graphlib import TopologicalSorter
from types import SimpleNamespace

from . import startup
from .acceptance import acceptance_errors, current_context
from .integration import available, PREFIX
from .tickets import Snapshot
from .verify import names, stable
from .evidence_core.requirements import check_references, verified_references
from .workspace import read_record, snapshot


def reviewed(row, proof, excluded):
    if row.get("review") != "pass" or type(row.get("high_risk")) is not bool:
        return False
    if not row["high_risk"]:
        return True
    axes = [row.get("standards_by"), row.get("behavior_by")]
    return (proof["reviews"]["high"] == "passed" and names(axes)
            and len(set(axes)) == 2 and not excluded.intersection(axes))


def released_heads(view, main, keys, facts):
    """Only a trusted host can replay ticket hashes retained before normal release."""
    lease = view.feature / ".sdd-owner"
    writer = main / ".sdd-writer"
    if read_record(lease, snapshot(lease)):
        return None
    if not snapshot(lease) or not snapshot(writer) or read_record(writer, snapshot(writer)) is not None:
        raise ValueError("缺正常释放依据")
    from .recovery.baseline import verify_closed
    verify_closed(view.feature)
    hashes, heads = {}, {}
    for key in keys:
        path = view.resolve(key)
        hashes[path.name] = snapshot(path)[2]
        lines = view.get(path).evidence.splitlines()
        record = next((line[len(PREFIX):] for line in lines if line.startswith(PREFIX)), None)
        if not record:
            raise ValueError("缺历史集成记录")
        heads[key] = json.loads(record)["head"]
    if facts.get("sealed_tickets") != hashes:
        raise ValueError("释放前核实的工单摘要不符")
    return heads


def assess(feature, main, head, graph, facts, context, *, replay=None):
    keys = graph["statuses"]
    proof = facts["verification"]
    if "trusted_context" in facts:
        context = dict(context, workspace=str(main))
        if facts["trusted_context"] != context:
            raise ValueError("验收现场与授权不符")
    view = replay or Snapshot(feature)
    history = released_heads(view, main, keys, facts) if replay else None
    if (sorted(facts["published_issues"]) != sorted(keys)
            or context.get("published_issues") != facts["published_issues"]
            or facts["candidate"] != head or context["version"] != head
            or proof["candidate"] != head or proof["tree"] != str(main)
            or proof["phase"] != "verified" or proof["ok"] is not True or proof["gaps"] != []
            or proof["reviews"]["high"] not in ("passed", "not_applicable")
            or not proof["targets"] or not proof["checks"] or proof.get("pending")
            or (proof["targets"] != ["development"] and proof.get("regression_ready") is not True)
            or any(row["status"] != "passed" for row in proof["checks"])
            or {k for k in proof["scope"].values() if isinstance(k, str)} != set(keys)
            or set(proof["tickets"]) != set(keys) or not stable(main, head)):
        raise ValueError("发布范围、候选或验证证据不符")
    passed = {row["identity"] for row in proof["checks"] if row["status"] == "passed"}
    workers = {view.get(view.resolve(key)).header["claim"]["worker"] for key in keys}
    if not workers.issubset(context.get("implementers", [])):
        raise ValueError("实施者清单遗漏实际认领人")
    from .review import excluded_reviewers
    excluded = excluded_reviewers(dict(context, high_risk=proof["reviews"]["high"] == "passed"))
    ready, gaps = [], {}
    for key in TopologicalSorter(graph["dependencies"]).static_order():
        row = facts["tickets"].get(key, {})
        landing = available(view, key) if history is None else history[key]
        if (keys[key] not in ("integrated", "resolved") or not landing
                or proof["tickets"][key] != landing):
            raise ValueError(f"{key} 集成记录失效")
        if any(dep in gaps for dep in graph["dependencies"][key]):
            gaps[key] = ["前置未结案"]
        elif (row.get("candidate") != head or not reviewed(row, proof, excluded)
              or not row.get("checks") or not isinstance(row["checks"], list)
              or not passed.issuperset(row["checks"]) or not row.get("results")):
            gaps[key] = ["缺票级审查或实测覆盖"]
        else:
            local = {k: context[k] for k in ("commands", "version", "dirty", "environment")}
            if "review_plan" in context:
                local.update({k: context[k] for k in ("review_plan", "high_risk", "main",
                                                     "implementers", "verifier", "workspace")})
                local["complex_parallel"] = True
            single = len(keys) == 1 and "trusted_context" in facts
            if single:
                local.update(changed=True, impact=context.get("impact"))
            errors = acceptance_errors(feature, key, context=dict(local, results=row["results"]), final=single)
            if errors:
                gaps[key] = errors
            elif keys[key] == "integrated":
                ready.append(key)
    return ready, gaps


def evidence_versions(feature, keys):
    view = Snapshot(feature)
    stamps = {}
    for key in keys:
        refs = verified_references(view, key)
        if refs is None:
            raise ValueError(f"{key} 验收材料失效")
        for name, expected in refs.items():
            stamp = snapshot(feature / name)
            if not stamp or stamp[2] != expected:
                raise ValueError(f"{key} 引用变化")
            stamps[name] = stamp
    return stamps


def coordinate(args, data, feature, main, pin, graph, head):
    args.authorized = data.pop("authorized", False) is True
    args.host_confirmed = data.pop("host_confirmed", False) is True
    args.revision = data.pop("revision", None)
    before = startup.versions(feature, main)
    report = feature / "evidence/acceptance.md"
    report_stamp = snapshot(report)
    context = current_context(feature)
    facts = deepcopy(startup.COMPLETION_POLICY(feature, head))
    if (not isinstance(facts, dict) or not isinstance(facts.get("verification"), dict)
            or not names([facts.get("evidence")]) or not names(facts.get("published_issues"))
            or not names(facts["verification"].get("targets"))):
        raise ValueError("缺少宿主核验材料")
    if data.keys() != {"run", "workspace", "base", "candidate", "published_issues", "targets", "evidence"}:
        raise ValueError("结案请求字段不完整或含未知字段")
    if (data.get("candidate") != head or data.get("published_issues") != facts["published_issues"]
            or not data.get("evidence") or data["evidence"] != facts["evidence"]
            or data.get("targets") != facts["verification"]["targets"]):
        raise ValueError("授权范围或证据引用不符")
    if "trusted_context" in facts and facts["verification"]["base"] != pin["base"]:
        raise ValueError("验证与准备起点不符")
    try:
        ready, gaps = assess(feature, main, head, graph, facts, context)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"结案材料不完整 {exc}") from exc
    checked = set(graph["statuses"]) - gaps.keys()
    refs = evidence_versions(feature, checked)
    revision = startup.approve(args, ["complete", pin, before, report_stamp, refs, ready, gaps,
                                      context, data, facts])

    def guard():
        if (startup.COMPLETION_POLICY(feature, head) != facts or current_context(feature) != context
                or startup.versions(feature, main) != before or snapshot(report) != report_stamp
                or startup.document_versions(feature) != pin["documents"]
                or startup.checkout(main) != pin["checkout"]
                or evidence_versions(feature, checked) != refs or not stable(main, head)):
            raise ValueError("结案现场变化，重新预览")

    guard()
    resolved = []
    if args.apply:
        for key in ready:
            path = startup.resolve_issue(feature, key)
            stamp = before[str(path)]
            request = SimpleNamespace(action="complete", feature=feature, issue=key, root=None,
                                      mtime_ns=str(stamp[1]), sha256=stamp[2])
            result = startup.dispatch(request, check=guard)
            new = snapshot(path)
            if not result["ok"] or (str(new[1]), new[2]) != (result["mtime_ns"], result["sha256"]):
                raise ValueError("结案写入不符")
            before[str(path)] = new
            resolved.append(key)
            guard()
    errors = acceptance_errors(feature, context=context)
    guard()
    return dict(ok=True, revision=revision, candidate=head, ready=ready, resolved=resolved,
                blockers=gaps, acceptance_errors=errors, delivery="pending", next="manual",
                acceptance="pending" if errors else "completed")


def compatibility(feature, facts, excluded):
    consumers = facts["consumers"]
    audit = facts["compatibility"]
    interfaces = {"F01", "F02", "F03", "F04", "F05", "F06", "R06"}
    if (set(consumers) != interfaces or set(audit["migration"]) != interfaces
            or audit["candidate"] != facts["candidate"] or audit["gaps"] != []
            or audit["legacy_calls"] != [] or not names([audit["auditor"]])
            or audit["auditor"] in excluded):
        raise ValueError("兼容审计、遗留调用或迁移清单未闭合")
    references = [audit[k] for k in ("signature", "recovery", "upgrade", "installation", "history")]
    for key, actual in consumers.items():
        migration = audit["migration"][key]
        if not names(actual) or not actual or sorted(actual) != sorted(migration):
            raise ValueError(f"{key} 消费方迁移不完整")
        references.extend(migration.values())
    for refs in references:
        if not check_references(feature, {"references": refs}):
            raise ValueError("缺兼容证据")


def whole(feature, graph, context, view):
    from .acceptance import _checkout
    head = context["version"]
    if startup.COMPLETION_POLICY is None:
        raise ValueError("须由匹配版本复核集成验收")
    try:
        facts = startup.COMPLETION_POLICY(feature, head)
        main = _checkout(feature, context)
        _, gaps = assess(feature, main, head, graph, facts, context, replay=view)
        review = facts["overall"]
        workers = [context["main"], *context["implementers"]]
        if (gaps or review["candidate"] != head or review["review"] != "pass"
                or review["verdict"] != "pass" or review["gaps"] != []
                or sorted(review["coverage"]) != sorted(graph["statuses"])
                or not names([review["reviewer"], review["verifier"]])
                or review["verifier"] != context["verifier"]
                or review["reviewer"] in [*workers, review["verifier"]]):
            raise ValueError("票级或整体审查及独立验收未闭合")
        compatibility(feature, facts, workers)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"缺少整体核验材料 {exc}") from exc
    return dict(context, workspace=str(main), changed=True, complex_parallel=True)
