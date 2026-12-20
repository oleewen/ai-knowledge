#!/usr/bin/env python3
"""Thin kb-link orchestration over Federation public check/repair exports."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.federation import check as federation_check  # noqa: E402
from modules.knowledge.federation import recovery  # noqa: E402
from modules.knowledge.federation.operations import apply, fingerprint, prepare  # noqa: E402
from modules.knowledge.federation.plan_legacy import legacy_plan  # noqa: E402
from modules.knowledge.federation.plans import dependency_plan  # noqa: E402

WRITE_ACTIONS = (
    "link", "reparent", "unlink", "consume-add", "consume-remove",
    "repair", "rewrite", "resume", "rollback",
)
LEGACY_ACTIONS = {
    "link": "link",
    "reparent": "link",
    "unlink": "unlink",
    "repair": "repair",
    "rewrite": "link",
}


STABLE_PLAN_KEYS = (
    "origin", "roots", "action", "checks", "steps",
    "validation", "limitations", "inventories",
)


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _plan_contents(plan) -> dict:
    record = plan.record
    return {key: record.get(key) for key in STABLE_PLAN_KEYS}


def _legacy(args: argparse.Namespace, action: str, dry_run: bool, baseline: list | None = None):
    ns = SimpleNamespace(
        source=args.doc,
        target_doc=args.target_doc or "",
        action=action,
        slot=args.slot or "",
        old_slot=args.old_slot or "",
        source_entry=args.source_entry or [],
        target_entry=args.target_entry or [],
        baseline=baseline if baseline is not None else (args.baseline or []),
        rewrite_http=args.action == "rewrite" or args.rewrite_http,
        downgrade_http=args.downgrade_http,
        consumer_root=args.consumer_root or [],
        dry_run=dry_run,
    )
    plan = legacy_plan(ns)
    prepared = prepare({
        "origin": plan.record["origin"],
        "roots": plan.record["roots"],
        "action": plan.record["action"],
        "record": plan.record,
    }, {"files": dict(plan.record["checks"])})
    result = apply(prepared["plan"], prepared["fingerprint"], dry_run=dry_run)
    return prepared, result


def _preview_payload(action: str, extra: dict) -> dict:
    payload = {"writes": False, "action": action, **extra}
    payload["approval"] = _digest({key: payload[key] for key in payload if key != "approval"})
    return payload


def _require_approve(args: argparse.Namespace, preview: dict) -> None:
    if not args.approve:
        raise ValueError(f"{args.action} 须先预览并提供 --approve")
    if args.approve != preview["approval"]:
        raise ValueError("计划已变化或未批准，请重新预览")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kb-link")
    parser.add_argument("action", choices=("view", "check", *WRITE_ACTIONS))
    parser.add_argument("--doc", required=True)
    parser.add_argument("--target")
    parser.add_argument("--target-doc")
    parser.add_argument("--slot")
    parser.add_argument("--old-slot")
    parser.add_argument("--authorize")
    parser.add_argument("--approve")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--journal")
    parser.add_argument("--backup")
    parser.add_argument("--rollback-target")
    parser.add_argument("--entity-id", action="append", default=[])
    parser.add_argument("--repository", default="")
    parser.add_argument("--source-entry", nargs=6, action="append", default=[])
    parser.add_argument("--target-entry", nargs=6, action="append", default=[])
    parser.add_argument("--baseline", nargs=2, action="append", default=[])
    parser.add_argument("--consumer-root", action="append", default=[])
    parser.add_argument("--rewrite-http", action="store_true")
    parser.add_argument("--downgrade-http", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    previewing = args.preview or args.dry_run
    try:
        if args.action == "view":
            print(json.dumps(federation_check.view(args.doc), ensure_ascii=False, sort_keys=True))
            return 0
        if args.action == "check":
            report = federation_check.check(args.doc, target=args.target)
            print(json.dumps(report, ensure_ascii=False, sort_keys=True))
            return 0 if report.get("ok") else 1
        if args.authorize != args.action:
            print(f"{args.action} 须单独授权 --authorize {args.action}", file=sys.stderr)
            return 1
        if args.action == "reparent" and not args.old_slot:
            raise ValueError("换父须提供 --old-slot")
        if args.action == "resume":
            preview = _preview_payload("resume", {
                "journal": args.journal or "",
                "fingerprint": fingerprint(args.journal) if args.journal else {"kind": "absent"},
            })
            if previewing:
                recovery.resume(args.journal, authorized=True, dry_run=True)
                print(json.dumps(preview, ensure_ascii=False, sort_keys=True, default=str))
                return 0
            _require_approve(args, preview)
            result = recovery.resume(args.journal, authorized=True, dry_run=False)
            report = federation_check.check(args.doc)
            print(json.dumps(
                {"writes": True, "action": "resume", "checked": True, "check": report, "result": result},
                ensure_ascii=False, sort_keys=True, default=str))
            return 0
        if args.action == "rollback":
            target = args.rollback_target or args.doc
            preview = _preview_payload("rollback", {
                "backup": args.backup or "",
                "target": target,
                "backup_fingerprint": fingerprint(args.backup) if args.backup else {"kind": "absent"},
                "target_fingerprint": fingerprint(target),
            })
            if previewing:
                print(json.dumps(preview, ensure_ascii=False, sort_keys=True, default=str))
                return 0
            _require_approve(args, preview)
            current = _preview_payload("rollback", {
                "backup": args.backup or "",
                "target": target,
                "backup_fingerprint": fingerprint(args.backup) if args.backup else {"kind": "absent"},
                "target_fingerprint": fingerprint(target),
            })
            if current["approval"] != args.approve:
                raise ValueError("预检后指纹变化，请重新预览")
            result = recovery.rollback(
                args.backup, target, authorized=True, expected=preview["target_fingerprint"]
            )
            report = federation_check.view(args.doc)
            print(json.dumps(
                {"writes": True, "action": "rollback", "checked": True, "check": report, "result": result},
                ensure_ascii=False, sort_keys=True, default=str))
            return 0
        if args.action in {"consume-add", "consume-remove"}:
            plan = dependency_plan(
                args.doc, args.target_doc, args.repository, args.entity_id,
                remove=args.action == "consume-remove", consumers=args.consumer_root)
            preview = _preview_payload(args.action, {"plan": _plan_contents(plan)})
            if previewing:
                plan.execute(dry_run=True)
                print(json.dumps(preview, ensure_ascii=False, sort_keys=True, default=str))
                return 0
            _require_approve(args, preview)
            result = plan.execute(dry_run=False)
            report = federation_check.check(args.doc)
            print(json.dumps(
                {"writes": True, "action": args.action, "checked": True, "check": report, "result": result},
                ensure_ascii=False, sort_keys=True, default=str))
            return 0
        prepared, _ = _legacy(args, LEGACY_ACTIONS[args.action], dry_run=True)
        preview = _preview_payload(args.action, {
            "rewrite_http": args.action == "rewrite" or args.rewrite_http,
            "old_slot": args.old_slot or "",
            "fingerprint": prepared["fingerprint"],
        })
        if previewing:
            print(json.dumps(preview, ensure_ascii=False, sort_keys=True, default=str))
            return 0
        _require_approve(args, preview)
        baseline = [[path, json.dumps(value)] for path, value in prepared["fingerprint"].items()]
        _, result = _legacy(args, LEGACY_ACTIONS[args.action], dry_run=False, baseline=baseline)
        report = federation_check.check(args.doc)
        print(json.dumps({
            "writes": True,
            "action": args.action,
            "rewrite_http": args.action == "rewrite" or args.rewrite_http,
            "checked": True,
            "check": report,
            "result": result,
        }, ensure_ascii=False, sort_keys=True, default=str))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
