"""Cooperative rotation under both existing locks. Never save bearer secrets."""
import json
from contextlib import ExitStack, nullcontext
from datetime import datetime, timezone
from pathlib import Path
import secrets

import yaml

from . import session
from ..evidence_core.requirements import check_references
from ..ownership import locked, publish, signature
from .preflight import inventory, inspect_checkout
from .baseline import baseline_refs, checksum, placeholders
from ..tickets import Snapshot, execution_records
from ..workspace import digest, read_record, resolve_issue, snapshot, verify

LOG = ".sdd-recovery.json"


def journal(feature):
    path = feature / LOG
    stamp = snapshot(path)
    if not stamp:
        return {"history": [], "pending": None}
    record = json.loads(path.read_bytes())
    verify(path, stamp)
    if (not isinstance(record, dict) or record.get("format_version") != 1
            or record.get("feature") != str(feature)
            or record.pop("checksum", None) != checksum(record)
            or not isinstance(record.get("history"), list) or "pending" not in record):
        raise ValueError("恢复进度异常，保留现场")
    for event in record["history"]:
        if not isinstance(event, dict) or not isinstance(event.get("retired"), dict):
            raise ValueError("恢复历史无效")
        check_references(feature, {"references": baseline_refs(event["retired"])})
    return record


def require_idle(feature):
    log = journal(feature)
    if log["pending"]:
        raise ValueError("恢复尚未完成，先核实并续做 session-recover")
    return log


def ticket_bytes(path, header):
    raw = path.read_bytes()
    nl = b"\r\n" if raw.startswith(b"---\r\n") else b"\n"
    _, sep, body = raw[len(nl)+3:].partition(nl + b"---" + nl)
    if not sep:
        raise ValueError("原票正文边界不明")
    text = yaml.safe_dump(header, allow_unicode=True, sort_keys=False).rstrip("\n")
    return b"---" + nl + text.encode().replace(b"\n", nl) + sep + body


def prepare(feature, owner, plan, fresh, token, previous):
    single = owner.get("mode") == "single"
    if single and len(plan["active"]) != 1:
        raise ValueError("单票恢复要求唯一活动认领")
    if owner.get("mode") not in ("single", "dispatch"):
        raise ValueError("当前模式或基线尚不支持恢复")
    updates = {}
    for key in plan["active"]:
        path = resolve_issue(feature, key)
        header = Snapshot(feature).get(path).header
        if single and previous:
            published = previous["outputs"].get(str(path)) or previous.get("reclaimed")
            if published and list(plan["files"][str(path)]) == published:
                fresh["resumed_claim"] = signature(token, "resume:" + key, header["claim"])
                continue
        claim = header.pop("claim")
        header.update(status="pending", reason="凭据遗失，恢复后重新认领验收")
        if single:
            claim.pop("signature")
            claim["started_at"] = datetime.now(timezone.utc).isoformat()
            claim["signature"] = signature(token, key, claim)
            header.update(status="claimed", claim=claim)
        updates[path] = ticket_bytes(path, header)
    return updates


def reconcile(feature, plan, pending):
    if not pending:
        return
    if plan["trees"] != pending["trees"] or plan["changes"] != pending["changes"]:
        raise ValueError("中断后工作区已变化")
    files = {k: v for k, v in plan["files"].items() if k != str(feature / LOG)}
    if files.keys() != pending["files"].keys():
        raise ValueError("中断后文件范围已变化")
    for name, before in pending["files"].items():
        now = files[name]
        if (list(now or ()) != (before or []) and
                (not now or list(now) != pending["outputs"].get(name))):
            raise ValueError(f"中断后文件已变化 {name}")


def rotate(feature, owner, args, plan, log, identity):
    path = feature / LOG
    token = secrets.token_urlsafe(32)
    fresh = dict(owner, session=identity, proof=digest(token.encode()))
    records = execution_records(feature)
    retired = {} if placeholders(records) else {
        k: v for k, v in records.items() if not k.startswith(("sealed-", "abandoned-"))}
    updates = {}
    if retired:
        history = {k: v for k, v in records.items() if k not in retired}
        updates[feature / "execution.yaml"] = yaml.safe_dump(
            history or {"base": {"format_version": 1}}).encode()
    fresh.pop("resumed_claim", None)
    updates.update(prepare(feature, owner, plan, fresh, token, log["pending"]))
    data = json.dumps(fresh).encode()
    updates[Path(owner["workspace"]) / ".sdd-writer"] = data
    updates[feature / ".sdd-owner"] = data
    versions = {Path(k): v for k, v in plan["files"].items()}
    versions.setdefault(path, None)
    previous = log["pending"]
    event = dict(time=datetime.now(timezone.utc).isoformat(), run=owner["run"],
                 reason="凭据遗失", approval=plan["digest"], automatic=args.auto,
                 active=plan["active"], mode=owner.get("mode"))
    baseline = dict(trees=plan["trees"], changes=plan["changes"],
                    references=plan["references"], requirements=plan["requirements"])
    event.update(retired=retired, baseline=baseline,
                 signature=signature(token, plan["digest"], baseline))
    pending = dict(trees=plan["trees"], changes=plan["changes"],
                   files={k: v for k, v in plan["files"].items() if k != str(path)},
                   outputs={})
    writer = Path(owner["workspace"]) / ".sdd-writer"
    if previous and versions[writer][2] != versions[feature / ".sdd-owner"][2]:
        pending["split_writer"] = versions[writer]
    if previous:
        event["resumed"] = True
        if "resumed_claim" in fresh:
            pending["reclaimed"] = versions[resolve_issue(feature, plan["active"][0])]
    log["history"].append(event)

    def guard():
        from ..publish import require_complete
        require_complete(feature, locked=True)
        for file, expected in versions.items():
            verify(file, expected)
        for name, change in plan["changes"].items():
            verify(Path(name), tuple(change[1:]) if change[1] else None)

    def check_scope():
        changes = {}
        for root, tree in plan["trees"].items():
            if inspect_checkout(Path(root), feature, changes, writer.parent) != tree:
                raise ValueError("工作树发生变化")
        if changes != plan["changes"]:
            raise ValueError("未提交修改发生变化")
        current = {p for p in feature.rglob("*") if p.is_file() or p.is_symlink()}
        if current != {p for p, v in versions.items() if v and p.is_relative_to(feature)}:
            raise ValueError("任务文件范围发生变化")

    def checkpoint(value):
        log.update(format_version=1, feature=str(feature), pending=value)
        data = json.dumps(dict(log, checksum=checksum(log))).encode()
        versions[path] = publish(path, versions[path], data, guard)
        guard()

    def remember(stamp):
        # Exchange preserves inode, mtime and bytes. Persist all three first.
        pending["outputs"][str(file)] = stamp
        checkpoint(pending)

    check_scope()
    checkpoint(pending)
    for file, content in updates.items():
        check_scope()
        guard()
        versions[file] = publish(file, versions[file], content, guard, prepared=remember)
        guard()
    check_scope()
    checkpoint(None)
    check_scope()
    return dict(ok=True, token=token, recovered=plan["active"], action="resume")


def recover_session(feature, args):
    lease = feature / ".sdd-owner"
    with locked(feature):
        from ..publish import require_complete
        require_complete(feature, locked=True)
        owner = read_record(lease, snapshot(lease))
        if not owner:
            raise ValueError("无活动占用")
        main = Path(owner["workspace"])
        with locked(main) if main != feature else nullcontext():
            log = journal(feature)
            route = session.guidance(owner, args)
            pending = log["pending"]
            if route["action"] != "manual":
                if args.auto or args.approve is not None:
                    raise ValueError("请先按会话归属指引操作")
                return dict(route, ready=False)
            identity = session.verified_identity()
            auto = bool(identity and owner.get("session") == identity and not args.owned)
            retired = {name for event in log["history"] for name in baseline_refs(event["retired"])}
            plan = inventory(feature, owner, args.owned, pending, retired)
            reconcile(feature, plan, pending)
            plan.update(automatic=auto and plan["ready"], interrupted=bool(pending))
            plan["digest"] = checksum([plan, identity, args.cannot_return])
            if not args.auto and args.approve is None:
                return plan
            if (not plan["ready"] or (args.auto and not auto)
                    or (not args.auto and args.approve != plan["digest"])):
                raise ValueError("现场、会话归属或授权不符")
            with ExitStack() as workers:
                for root in sorted(map(Path, plan["trees"])):
                    if root not in (main, feature):
                        workers.enter_context(locked(root))
                return rotate(feature, owner, args, plan, log, identity)
