"""Opt-in host supplies dedicated checkouts and trusted scope/check policies."""
from copy import deepcopy
import json
import os
import re
import subprocess
from pathlib import Path
from uuid import uuid4

from .acceptance import requirements_digest
from .config import git
from .integration import check_plan, clean_head
from .tickets import execution_records
from .workspace import digest, snapshot, verify
from .ownership import locked, publish, signature
from .recovery.baseline import checkout, document_versions, git as query, materials, signed_record


def command(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SDD_", "GIT_"))}
    return subprocess.run(["git", "--no-replace-objects", *args], cwd=root, env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=30)


def delta(root, start, end):
    paths = query(root, "diff", "--no-renames", "--name-only", "-z", start, end).split("\0")[:-1]
    return dict(paths=paths, diff=digest(git.diff(root, base=start, target=end, renames=False)))


def reproduce(root, left, right):
    result = command(root, "merge-tree", "--write-tree", "-z", left, right)
    if result.returncode not in (0, 1):
        raise ValueError(os.fsdecode(result.stderr))
    tree, details = result.stdout.split(b"\0", 1)
    return tree.decode(), os.fsdecode(details) if result.returncode else ""


def history(root, base, h, s, approvals):
    """Trusted host pins previously verified integration sources and scope per sync."""
    integrated = set(query(root, "rev-list", "--first-parent", f"{base}..{h}").splitlines())
    trace = []
    before = base
    for commit in query(root, "rev-list", "--first-parent", "--reverse", f"{base}..{s}").splitlines():
        parents = query(root, "show", "-s", "--format=%P", commit).split()
        if len(parents) not in (1, 2) or parents[0] != before:
            raise ValueError("起点或父提交不符")
        step = dict(before=before, commit=commit)
        start = before
        if len(parents) == 2:
            source = parents[1]
            proof = approvals.get(commit, {})
            if (not trace or proof.get("before") != before or proof.get("source") != source
                    or not isinstance(proof.get("authorization"), str)
                    or not proof["authorization"].strip()
                    or source not in integrated):
                raise ValueError("同步来源或授权不符")
            start, conflicts = reproduce(root, before, source)
            step.update(source=source, authorization=proof["authorization"],
                        tree=start, conflicts=conflicts)
        step.update(delta(root, start, commit))
        if start != before and (step["paths"] or step["conflicts"]):
            if proof.get("resolution") != step["diff"]:
                raise ValueError(f"同步额外编辑或冲突未核准 {step}")
        trace.append(step)
        before = commit
    if not trace or before != s:
        raise ValueError("缺少本票提交")
    return trace


def advance(args, ticket, claim, root, path, token, host, guard, pin):
    host = dict(host)
    source, trial = Path(host["source"]), Path(host["trial"])
    with locked(source), locked(trial):
        failure = dict(issue=ticket["id"], expected=args.expected_head, source=args.commit,
                       trial=str(trial), workspace=str(source), claim=ticket["claim"]["signature"],
                       command="integrate")
        try:
            return merge(args, ticket, claim, root, path, token, host, guard, pin, source, trial, failure)
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
            failure["output"] = str(error)
            if isinstance(error, subprocess.CalledProcessError):
                output = os.fsdecode(error.stdout or "") + os.fsdecode(error.stderr or "")
                cmd = error.cmd
                if isinstance(cmd, (list, tuple)):
                    cmd = [os.fsdecode(arg) for arg in cmd]
                else:
                    cmd = os.fsdecode(cmd)
                failure.update(command=cmd, output=output or str(error))
            if git.common_dir(trial) == git.common_dir(root):
                failure.update(conflicts=query(trial, "diff", "--name-only", "--diff-filter=U",
                                               "-z").split("\0")[:-1],
                               status=os.fsdecode(git.status(trial)),
                               delta=os.fsdecode(git.diff(trial)))
            failure["signature"] = signature(token, "failure:" + ticket["id"], failure)
            report = path.parent.parent / f".sdd-failure-{uuid4().hex}"
            publish(report, None, json.dumps(failure).encode(), guard)
            raise ValueError(f"试合并失败，保留现场 {report}：{error}") from error


def merge(args, ticket, claim, root, path, token, host, guard, pin, source, trial, failure):
    key = ticket["id"]
    h, s = args.expected_head, args.commit
    target, branch = host["target"], host["branch"]
    main, work, sandbox = map(checkout, (root, source, trial))
    if (len({main["common"], work["common"], sandbox["common"]}) != 1
            or len({target, branch, claim["branch"]}) != 3
            or not isinstance(args.self_check, str) or not args.self_check.strip()
            or not all(isinstance(x, str) and re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", x)
                       for x in (claim["base"], h, s))
            or not git.is_ancestor(root, claim["base"], h)):
        raise ValueError("试合并工作区、起点或自检不符")

    feature = path.parent.parent
    records = execution_records(feature)
    evidence = None
    if records or claim.get("allocation"):
        live, _ = materials(feature, records, token)
        anchor = live.get(ticket["claim"]["signature"])
        if (not anchor or anchor.get("issue") != key or anchor["workspace"] != str(source)
                or anchor["source"] != work or anchor["integration"] != main
                or anchor["base"] != claim["base"] or anchor["worker"] != claim["worker"]
                or anchor["requirements"] != claim["requirements_digest"]
                or anchor.get("documents") != document_versions(feature)):
            raise ValueError("实施基线与认领不符")
        evidence = feature / anchor["evidence"]
        stamp_before = snapshot(evidence)
        if not stamp_before or stamp_before[2] != anchor["sha256"]:
            raise ValueError("基线证据变化")

    approvals = deepcopy(host["sync"])

    def validate(head, candidate):
        from .integration import cross_host
        live = cross_host(key, getattr(args, "authority", None))
        if not live or live != host or live["sync"] != approvals:
            raise ValueError("集成授权变化")
        guard()
        if evidence:
            verify(evidence, stamp_before)
            if anchor["documents"] != document_versions(feature):
                raise ValueError("实施文档变化")
        if (clean_head(root, target) != (main, head)
                or clean_head(source, claim["branch"]) != (work, s)
                or clean_head(trial, branch) != (sandbox, candidate)
                or git.status(root, ignored=True) not in (b"?? .sdd-writer\0", b"!! .sdd-writer\0")
                or git.status(source, ignored=True) or git.status(trial, ignored=True)
                or requirements_digest(path.parent.parent, key) != claim["requirements_digest"]):
            raise ValueError("试合并现场变化")

    current = git.resolve_commit(root)
    resume = current != h
    validate(current, current)
    trace = history(root, claim["base"], h, s, approvals)
    candidate = current if resume else git.merge_isolated(
        trial, claim["branch"], branch=branch, expected=h, source_head=s).after[1]
    failure.update(candidate=candidate, trace=trace)
    if query(root, "show", "-s", "--format=%P", candidate) != f"{h} {s}":
        raise ValueError("候选父提交不符")
    expected, conflicts = reproduce(root, h, s)
    if conflicts or query(root, "rev-parse", candidate + "^{tree}") != expected:
        raise ValueError("候选不可重现")
    net = delta(root, h, candidate)
    paths = net["paths"]
    if not paths or any(p.split("/")[0].casefold() == ".sdd-writer" for p in paths):
        raise ValueError("落地范围不符")
    landing = dict(issue=key, claim=ticket["claim"]["signature"], base=claim["base"],
                   requirements=claim["requirements_digest"], self_check=args.self_check,
                   head=candidate, expected=h, source=s, trace=trace, commits=[step["commit"] for step in trace],
                   integration=main, implementation=work, ticket_version=list(snapshot(path)),
                   **net)

    failure.update(landing)

    def checks(phase, workspace, identity, receipt=None):
        request = dict(landing, phase=phase, workspace=str(workspace), identity=identity)
        plan, runners = check_plan(request, host["review"], receipt)
        failure.update(phase=phase, command=[item["command"] for item in plan["checks"]])
        for run in runners:
            if not callable(run) or run() is not True:
                raise ValueError("落地检查失败")
        if check_plan(request, host["review"], receipt)[0] != plan:
            raise ValueError("检查输入变化")
        return dict(request, review=plan)

    journal = path.parent.parent / f".sdd-trial-{landing['claim']}-{candidate}"
    proof = "trial:" + key
    if resume:
        stamp = snapshot(journal)
        if not stamp:
            raise ValueError("缺少试合并签名")
        receipt = json.loads(journal.read_bytes())
        verify(journal, stamp)
        if (not signed_record(token, proof, receipt) or receipt["identity"] != sandbox
                or any(receipt.get(k) != v for k, v in landing.items())):
            raise ValueError("试合并签名或现场不符")
    else:
        validate(h, candidate)
        receipt = checks("trial", trial, sandbox)
        receipt["signature"] = signature(token, proof, receipt)
        stamp = publish(journal, None, json.dumps(receipt).encode(), guard)
        validate(h, candidate)
        verify(journal, stamp)
        # Foundation fast_forward rejects even the mandatory live writer lease.
        command(root, "merge", "--ff-only", "--no-autostash",
                "--no-overwrite-ignore", "--", candidate).check_returncode()
    validate(candidate, candidate)
    result = checks("landed", root, main, None if resume else receipt["review"])
    validate(candidate, candidate)

    def recheck():
        verify(journal, stamp)
        validate(candidate, candidate)

    pin(recheck)
    return dict(result, trial=receipt)
