"""Operator-authorized retirement of an abandoned dispatch. Never issues a token."""
from datetime import datetime, timezone
from pathlib import Path
import re

import yaml

from ..acceptance import _final, requirements_digest
from ..evidence_core.requirements import _ticket, check_references, evidence_record
from ..ownership import graph_snapshot, locked, publish, publish_pair
from .baseline import (DOCUMENTS, baseline_refs, checkout, checksum, git, materials,
                       ticket_refs, verify_closed)
from ..evidence_core.stage import compliant
from ..tickets import Snapshot, execution_records, inspect_feature, parse_markdown, yaml_blocks
from ..workspace import read_record, resolve_feature, snapshot, verify


def require(ok, message):
    if not ok:
        raise ValueError(message)


def accepted(other, issue, original, base, repo):
    view = Snapshot(other)
    graph = inspect_feature(other, snapshot=view)
    require(graph["ok"] and set(graph["statuses"].values()) == {"resolved"},
            "续作尚未全部验收")
    lease = other / ".sdd-owner"
    require(snapshot(lease) and read_record(lease, snapshot(lease)) is None, "续作尚未释放")
    verify_closed(other)
    _final(view, graph["statuses"], None)
    _ticket(view, issue, None, True)
    ticket = view.get(view.resolve(issue))
    claim = ticket.header.get("claim", {})
    anchors = [item["baselines"][claim["signature"]]
               for key, item in execution_records(other).items()
               if key.startswith("sealed-") and item["run"] == claim.get("run")
               and claim.get("signature") in item["baselines"]]
    require(len(anchors) == 1 and anchors[0].get("base") == base
            and anchors[0].get("issue") == issue and claim.get("base") == base
            and anchors[0]["requirements"] == requirements_digest(other, issue),
            "续作基线不匹配")
    def scope(parsed):
        body = view_bytes(parsed)
        return re.sub(r"(?m)^- \[[xX]\] ", "- [ ] ", body).strip()
    require(scope(original) == scope(view.resolve(issue)), "续作正文或验收条件不一致")
    report = other / "evidence/acceptance.md"
    point = evidence_record(ticket.blocks)
    final = point
    if len(graph["statuses"]) > 1 or report.exists():
        require(report.resolve() == report, "续作验收路径异常")
        data = report.read_bytes()
        final = evidence_record(yaml_blocks(data, parse_markdown(data)))
    versions = [base, point["version"], final["version"], git(repo, "rev-parse", "HEAD")]
    require(point["dirty"] == final["dirty"] == "clean" and base != point["version"]
            and all(re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", v) for v in versions),
            "续作提交不明确")
    for a, b in zip(versions, versions[1:]):
        git(repo, "--no-replace-objects", "merge-base", "--is-ancestor", a, b)
    return versions


def view_bytes(path):
    body = path.read_text().split("\n---\n", 1)[1]
    return body.split("\n## Evidence\n", 1)[0]


def clean(root, expected, base):
    require(root.resolve() == root and checkout(root) == expected
            and git(root, "rev-parse", "HEAD") == base, "工作树或提交偏离基线")
    meta = Path(expected["git_dir"])
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
                 "rebase-apply", "sequencer", "BISECT_START", "index.lock"):
        require(not (meta / name).exists(), "Git 操作尚未完成")
    entries = git(root, "status", "--porcelain", "-z", "--ignored",
                  "--untracked-files=all", "--ignore-submodules=none")
    for item in entries.split("\0"):
        if not item or item in ("!! .sdd-writer", "?? .sdd-writer"):
            continue
        if item[:3] in ("!! ", "?? ") and compliant(root, item[3:]):
            continue
        require(item.startswith("!! ") and "/__pycache__/" in item and item.endswith(".pyc")
                and not (root / item[3:]).is_symlink(), "工作树存在未核实内容")


def abandon(args):
    def resolve(name):
        return resolve_feature(Path.cwd(), explicit=name, root=args.root)
    feature, other = resolve(args.feature), resolve(args.continuation)
    require(feature != other and feature.parent == other.parent, "须指定同目录独立续作")
    with locked(feature), locked(other):
        from .transfer import require_idle
        require_idle(feature)
        require_idle(other)
        lease = feature / ".sdd-owner"
        old = snapshot(lease)
        owner = read_record(lease, old)
        require(owner and owner.get("mode") == "dispatch"
                and owner["feature"] == str(feature), "没有对应编排占用")
        main = Path(owner["workspace"])
        writer = main / ".sdd-writer"
        current = snapshot(writer)
        require(read_record(writer, current) == owner, "两份占用不一致")
        tracked = {lease: old, writer: current, **graph_snapshot(feature),
                   **graph_snapshot(other)}
        for folder in (feature, other):
            for name in DOCUMENTS:
                tracked[folder / name] = snapshot(folder / name)
        for p in (other / ".sdd-owner", other / "evidence/acceptance.md"):
            tracked[p] = snapshot(p)
        view = Snapshot(feature)
        graph = inspect_feature(feature, snapshot=view)
        active = {k: v for k, v in graph["statuses"].items() if v in ("claimed", "implemented")}
        require(graph["ok"] and active == {args.issue: "claimed"}, "仅允许唯一未实施认领")
        path = view.resolve(args.issue)
        ticket = view.get(path).header.copy()
        claim = ticket.pop("claim")
        execution = feature / "execution.yaml"
        records = execution_records(feature)
        live = {k: v for k, v in records.items() if re.fullmatch("[0-9a-f]{64}", str(k))}
        history = {k: v for k, v in records.items() if k not in live}
        materials(feature, history)
        anchor = live.get(claim["signature"])
        base = claim["base"]
        require(anchor and anchor.get("issue") == args.issue
                and anchor["worker"] == claim["worker"] and anchor["base"] == base
                and claim["run"] == owner["run"] and claim["workspace"] == str(main)
                and anchor["requirements"] == claim["requirements_digest"]
                == requirements_digest(feature, args.issue)
                and anchor["source"]["branch"] == claim.get("branch")
                and anchor["source"]["common"] == anchor["integration"]["common"],
                "原认领、基线或需求不匹配")
        work = Path(anchor["workspace"])
        repo = Path(git(feature, "rev-parse", "--show-toplevel"))
        require(checkout(repo)["common"] == anchor["integration"]["common"]
                and work != main, "仓库或工作区不匹配")
        with locked(main), locked(work):
            refs = ticket_refs(feature, view)
            refs.update(baseline_refs(live))
            versions = accepted(other, args.issue, path, base, repo)
            def check_inputs():
                for p, v in tracked.items():
                    verify(p, v)
                for folder in (feature, other):
                    require(set((folder / "issues").glob("*.md")) ==
                            {p for p in tracked if p.parent == folder / "issues"}, "工单图已变化")
            def guard():
                check_inputs()
                clean(main, anchor["integration"], base)
                clean(work, anchor["source"], base)
                require(snapshot(work / ".sdd-writer") is None, "实施工作区另有占用")
                require(git(repo, "rev-parse", "HEAD") == versions[-1], "目标提交已变化")
                check_references(feature, {"references": refs})
                verify_closed(other)
            guard()
            plan = dict(feature=str(feature), issue=args.issue, worker=claim["worker"],
                        run=owner["run"], continuation=str(other), versions=versions,
                        inputs=checksum({str(k): v for k, v in tracked.items()}))
            approval = checksum(plan)
            if args.approve is None:
                return dict(ok=True, preview=plan, approval=approval)
            require(args.approve == approval and args.dispatcher_exited
                    and args.exited_worker == claim["worker"], "须确认双方退出且摘要匹配")
            key = "abandoned-" + checksum(owner)
            require(key not in history, "异常记录已存在")
            raw = path.read_bytes()
            fields = dict(format_version=1, owner=owner, baselines=live, references=refs,
                          ticket=raw.decode(), plan=plan, approval=approval,
                          abandoned_at=datetime.now(timezone.utc).isoformat())
            history[key] = dict(fields, checksum=checksum([key, fields]))
            ticket.update(status="blocked", reason=f"凭据遗失，已由 {other.name} #{args.issue} 验收",
                          unblock_when="仅在明确要求重新实施原票时解除")
            nl = b"\r\n" if raw.startswith(b"---\r\n") else b"\n"
            head = yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False).encode()
            updated = b"---" + nl + head.replace(b"\n", nl) + b"---" + nl
            updated += raw.split(nl + b"---" + nl, 1)[1]
            undo = []
            try:
                for p, data in ((execution, yaml.safe_dump(history, allow_unicode=True).encode()),
                                (path, updated)):
                    prior = p.read_bytes()
                    tracked[p] = publish(p, tracked[p], data, guard)
                    undo.append((p, prior))
                verify_closed(feature)
                require(inspect_feature(feature)["ok"], "释放后工单图无效")
                guard()
                # publish_pair stages a temporary file in the integration worktree.
                publish_pair(lease, old, writer, current, b"null", check_inputs)
            except (ValueError, OSError):
                for p, prior in reversed(undo):
                    tracked[p] = publish(p, tracked[p], prior, guard)
                raise
            return dict(ok=True, status="blocked", released=True, record=key)
