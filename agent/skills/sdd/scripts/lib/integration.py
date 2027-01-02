"""Serial and isolated landing. Only a compatible host may install a trusted project policy."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import secrets

from .acceptance import requirements_digest
from .ownership import signature, verified_claim
from .recovery.baseline import checkout, git, signed_record
from .tickets import parse_markdown
from .workspace import digest, read_record, snapshot

# In-process host adapters only. The CLI binds a per-request authority instead.
SERIAL_POLICY = None
CROSS_POLICY = None
PREFIX = "SDD-Integration-v1 "


def clean_head(root, branch):
    identity = checkout(root)
    if identity["branch"] != branch or git(
            root, "status", "--porcelain", "-z", "--untracked-files=all",
            "--ignore-submodules=none") not in ("", "?? .sdd-writer\0"):
        raise ValueError("串行分支不符或工作树未交回干净")
    return identity, git(root, "rev-parse", "HEAD")


def direct(root, claim, head):
    base = claim["base"]
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", base) or base == head:
        raise ValueError("起点须为不同的完整提交")
    git(root, "merge-base", "--is-ancestor", base, head)
    span = f"{base}..{head}"
    if git(root, "rev-list", "--merges", span):
        raise ValueError("串行提交不得含合并")
    commits = git(root, "rev-list", "--reverse", span).splitlines()
    paths = git(root, "diff", "--no-renames", "--name-only", "-z", base, head).split("\0")[:-1]
    if not paths:
        raise ValueError("无落地差异")
    delta = git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary", base, head)
    return dict(base=base, commits=commits, paths=paths, diff=digest(os.fsencode(delta)))


def check_plan(landing, policy=None, trial=None, *, serial=None):
    """The host audits all commits, scope and handback, and supplies trusted runners."""
    reviewer = policy or serial or SERIAL_POLICY
    if not callable(reviewer):
        raise ValueError("缺少宿主策略")
    review = reviewer(deepcopy(landing))
    if policy and (not isinstance(review, dict) or review.get("trace") != landing["trace"]):
        raise ValueError("缺少分段归属审核")
    if not isinstance(review, dict) or not all(
            isinstance(review.get(k), str) and review[k].strip() for k in ("scope", "handback")):
        raise ValueError("缺少范围或交回依据")
    if any(review.get(k) != landing[k] for k in ("commits", "diff", "claim")):
        raise ValueError("归属核实未覆盖本次认领、完整提交或落地差异")
    checks = review.get("checks")
    if not isinstance(checks, list) or not checks:
        raise ValueError("缺少落地检查")
    plan = dict(scope=review["scope"], handback=review["handback"], checks=[])
    if "authority" in review:
        plan["authority"] = review["authority"]
    runners = []
    for index, check in enumerate(checks):
        fields = ("command", "inputs", "coverage", "dependencies", "environment")
        if not isinstance(check, dict) or not all(
                isinstance(check.get(k), str) and check[k].strip() for k in fields):
            raise ValueError("落地检查输入不完整")
        expected = {k: landing[k] for k in ("workspace", "identity", "head")}
        expected.update({k: check[k] for k in fields}, result="pass",
                        reuse=check.get("reuse") is True, formal=check.get("formal") is not False)
        reuse = expected["reuse"] and not expected["formal"] and check.get("receipt") == expected
        if policy:
            reuse = False
            if trial and index < len(trial["checks"]):
                prior = trial["checks"][index]
                reuse = (expected["reuse"] and not expected["formal"]
                         and all(expected[k] == prior[k] for k in (*fields, "head", "reuse", "formal"))
                         and review["scope"] == trial["scope"])
        source = "equivalent" if reuse else landing.get("phase", "landed")
        plan["checks"].append(dict(expected, source=source))
        if not reuse:
            runners.append((plan["checks"][-1], check.get("run"), check.get("observed")))
    return plan, runners


def run_checks(landing, policy=None, trial=None, *, serial=None, failure=None):
    plan, runners = check_plan(landing, policy, trial, serial=serial)
    expected = deepcopy(plan)
    for row, run, observed in runners:
        try:
            if not callable(run) or run() is not True:
                raise ValueError("落地检查失败")
        finally:
            if observed is not None:
                for key in ("command", "coverage"):
                    if key in observed:
                        row[key] = observed[key]
            if failure is not None:
                failure["command"] = row["command"]
    # Compare approved inputs before returning the actual dispatch for signing.
    if check_plan(landing, policy, trial, serial=serial)[0] != expected:
        raise ValueError("落地现场或检查输入变化")
    return plan


def cross_host(key, authority):
    if authority:
        return authority.cross()
    return CROSS_POLICY(key) if CROSS_POLICY else None


def verify_repair_tip(root, repair, head):
    if git(root, "rev-parse", "--verify", "refs/heads/" + repair["branch"]) != head:
        raise ValueError("修复分支与落地范围不符")


def integrate(args, ticket, owner, token, graph, path, body, nl, guard=None, pin=None):
    key = ticket["id"]
    authority = getattr(args, "authority", None)
    host = cross_host(key, authority)
    if hasattr(args, "landing_host") and args.landing_host != host:
        raise ValueError("集成策略变化")
    serial = authority.review if authority else None
    if host is None and serial is None and SERIAL_POLICY is None:
        raise ValueError("缺少宿主授权，禁止登记 integrated")
    if ticket["status"] != "implemented" or key in graph["unmet_dependencies"]:
        raise ValueError("须已实施且前置可用")
    claim = verified_claim(ticket, owner, token)
    root = Path(owner["workspace"])
    if host is not None:
        from .cross import advance
        record = advance(args, ticket, claim, root, path, token, host, guard, pin)
        return register(ticket, token, record, body, nl)
    identity, head = clean_head(root, claim.get("branch"))
    requirements = requirements_digest(path.parent.parent, key)
    if (head != args.expected_head or head != args.commit or not isinstance(args.self_check, str)
            or not args.self_check.strip()
            or requirements != claim["requirements_digest"]):
        raise ValueError("提交、预期头、需求或自检依据不符")
    landing = dict(issue=key, workspace=str(root), identity=identity, head=head,
                   claim=ticket["claim"]["signature"], requirements=requirements,
                   self_check=args.self_check, **direct(root, claim, head))
    if "repair" in claim or "repair" in ticket:
        repair = ticket.get("repair", {})
        if (not signed_record(token, "repair:" + key, repair)
                or repair["signature"] != claim.get("repair")
                or repair["base"] != claim["base"]):
            raise ValueError("修复签名或起点不符")
        verify_repair_tip(root, repair, head)
        landing["repair"] = ticket.pop("repair")
    review = run_checks(landing, serial=serial)
    if clean_head(root, claim["branch"]) != (identity, head):
        raise ValueError("落地现场或检查输入变化")
    record = dict(landing, review=review)
    return register(ticket, token, record, body, nl)


def register(ticket, token, record, body, nl):
    key = ticket["id"]
    record["signature"] = signature(token, "integrate:" + key, record)
    ticket["status"] = "integrated"
    line = (PREFIX + json.dumps(record, sort_keys=True)).encode()
    for section in parse_markdown(body)["sections"]:
        if section["level"] == 2 and section["heading"] == "Evidence":
            start = section["start_byte"]
            end = start + len(body[start:].splitlines()[0])
            return body[:end] + nl * 2 + line + nl + body[end:]
    return body.rstrip() + nl * 2 + b"## Evidence" + nl * 2 + line + nl


def latest_landing(parsed):
    lines = [s for s in parsed.evidence.splitlines() if s.startswith(PREFIX)]
    return json.loads(lines[0][len(PREFIX):])


def available(view, key, *, historical=False):
    """A live signed landing permits implementation only, never acceptance."""
    try:
        parsed = view.get(view.resolve(key))
        claim = parsed.header["claim"]
        record = latest_landing(parsed)
        impact = parsed.header.get("impact")
        current = requirements_digest(view.feature, key)
        if not historical and impact and (impact["action"] == "rework" or impact["requirements"] != current):
            return False
        token = os.environ.get("SDD_TOKEN", "")
        lease = view.feature / ".sdd-owner"
        owner = read_record(lease, snapshot(lease))
        root = Path(claim["workspace"])
        writer = root / ".sdd-writer"
        if (not token or not owner or owner["proof"] != digest(token.encode())
                or owner["feature"] != str(view.feature) or owner["workspace"] != str(root)
                or owner["run"] != claim["run"] or read_record(writer, snapshot(writer)) != owner
                or not signed_record(token, key, claim)
                or not signed_record(token, "integrate:" + key, record)
                or record["claim"] != claim["signature"]
                or record["requirements"] != claim["requirements_digest"]
                or checkout(root) != record["identity"]):
            return False
        if not historical and (record["requirements"] != current or "reassessment" in parsed.header):
            review = parsed.header.get("reassessment")
            if (not signed_record(token, "assess:" + key, review)
                    or review["claim"] != claim["signature"] or review["requirements"] != current
                    or review["impact"] != impact):
                return False
        git(root, "merge-base", "--is-ancestor", record["head"], "HEAD")
        if git(root, "--literal-pathspecs", "diff", "--name-only",
               record["head"], "HEAD", "--", *record["paths"]):
            return False
        return record["head"]
    except (ValueError, OSError, IndexError, KeyError, TypeError):
        return False


def contains_requirements(graph, key, root):
    """Check a newly provisioned checkout against the verified dependency closure."""
    if not graph["ok"] or key not in graph["ready"]:
        return False
    heads = graph.get("integrated_heads", {})
    pending = list(graph["dependencies"][key])
    seen = set()
    try:
        if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
            return False
        head = git(root, "rev-parse", "HEAD")
        while pending:
            ref = pending.pop()
            if ref in seen:
                continue
            seen.add(ref)
            if graph["statuses"][ref] == "integrated":
                if head not in heads.values():
                    return False
                git(root, "merge-base", "--is-ancestor", heads[ref], head)
            pending.extend(graph["dependencies"][ref])
        return git(root, "rev-parse", "HEAD") == head
    except (OSError, ValueError, KeyError):
        return False


def require_serial_start(args, owner, graph, issue):
    root = Path(owner["workspace"])
    _, head = clean_head(root, args.branch)
    heads = graph["integrated_heads"]
    integrated = {key for key, state in graph["statuses"].items() if state == "integrated"}
    if (args.base != head or heads.keys() != integrated or head not in heads.values()
            or not contains_requirements(graph, issue, root)):
        raise ValueError("串行复用须从最近核实的集成头开始")
    for landed in heads.values():
        git(root, "merge-base", "--is-ancestor", landed, head)
    if any(s in ("claimed", "implemented") for s in graph["statuses"].values()):
        raise ValueError("串行工作区仍有活动认领")


def historical_heads(view, graph):
    heads = {}
    for key, state in graph["statuses"].items():
        if state == "resolved":
            # Legacy closures without landing evidence supply no head.
            evidence = view.get(view.resolve(key)).evidence
            if not any(line.startswith(PREFIX) for line in evidence.splitlines()):
                continue
        elif state != "integrated":
            continue
        heads[key] = available(view, key, historical=True)
    return heads


def assess(args, ticket, owner, token, graph, path):
    """Host-only decision under dispatch locks, before handing out repair work."""
    from .change import _verified_decision
    from .tickets import Snapshot

    key = ticket["id"]
    if (SERIAL_POLICY is None or owner.get("mode") != "dispatch"
            or ticket["status"] not in ("integrated", "resolved")
            or key in graph["unmet_dependencies"] or not _verified_decision(args.decision)
            or not args.problem.strip()):
        raise ValueError("缺少集成状态、问题或影响依据")
    view = Snapshot(path.parent.parent)
    original = available(view, key, historical=True)
    landed = historical_heads(view, graph)
    if not original or not all(landed.values()) or args.expected_head not in {original, *landed.values()}:
        raise ValueError("集成头不可用，先隔离恢复")
    action, reason, proof = args.decision
    current = requirements_digest(view.feature, key)
    if action == "unaffected" and available(view, key):
        return False
    if action != "rework":
        impact = dict(action=action, reason=reason, requirements=current)
        review = dict(claim=ticket["claim"]["signature"], requirements=current,
                      impact=impact.copy(), proof=proof, head=args.expected_head)
        review["signature"] = signature(token, "assess:" + key, review)
        ticket.update(impact=impact, reassessment=review)
        if action == "reverify":
            ticket["status"] = "integrated"
        return True
    prior = latest_landing(view.get(path)).get("repair", {})
    number = prior.get("number", 0) + 1
    failures = prior["failures"] + 1 if prior.get("problem") == args.problem else 0
    claim = ticket.pop("claim")
    repair = dict(problem=args.problem, decision=args.decision, original=original,
                  previous=claim, base=args.expected_head, number=number, failures=failures,
                  branch=f"ticket-{key}-fix-{number}")
    repair["signature"] = signature(token, "repair:" + key, repair)
    ticket.pop("impact", None)
    ticket.pop("reassessment", None)
    ticket.update(status="pending", reason=reason, reopen_id=secrets.token_hex(16), repair=repair)
    if failures >= 2:
        ticket.update(status="blocked", unblock_when="停止自动修复，分析根因并确认修复方案")
    return True


def repair_start(args, ticket, owner, token, graph, *, create):
    repair = ticket["repair"]
    root = Path(owner["workspace"])
    if (not signed_record(token, "repair:" + ticket["id"], repair)
            or args.branch != repair["previous"]["branch"]
            or clean_head(root, args.branch)[1] != args.base
            or any(s in ("claimed", "implemented") for s in graph["statuses"].values())):
        raise ValueError("须从核实的集成头开修复分支")
    git(root, "merge-base", "--is-ancestor", repair["base"], args.base)
    branch = repair["branch"]
    ref = "refs/heads/" + branch
    if create and not git(root, "for-each-ref", "--format=%(refname)", ref):
        git(root, "branch", "--no-track", branch, args.base)
    verify_repair_tip(root, repair, args.base)


def bind_repair(ticket, args, owner, token, graph):
    from .tickets import Snapshot

    key = "repair:" + ticket["id"]
    repair = ticket["repair"]
    if not signed_record(token, key, repair):
        raise ValueError("修复签名无效")
    heads = historical_heads(Snapshot(Path(owner["feature"])), graph)
    if not all(heads.values()) or args.base not in {repair["base"], *heads.values()}:
        raise ValueError("先恢复集成头")
    repair.pop("signature")
    repair["base"] = args.base
    repair["signature"] = signature(token, key, repair)
    return repair["signature"]
