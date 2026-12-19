#!/usr/bin/env python3
"""Thin sdx-decision orchestration over Decision public APIs."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.sdx import decision  # noqa: E402


def _approval(subject: str, approver: str, basis: str, approved_at: str | None) -> decision.Approval:
    stamp = datetime.fromisoformat(approved_at) if approved_at else datetime.now(timezone.utc)
    return decision.Approval(subject, approver, stamp, basis)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdx-decision")
    parser.add_argument("action", choices=("query", "preview", "approve", "rebuild"))
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--library", required=True)
    parser.add_argument("--adr")
    parser.add_argument("--target")
    parser.add_argument("--approver")
    parser.add_argument("--basis")
    parser.add_argument("--approved-at")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        if args.action == "query":
            records = decision.scan_adrs(args.directory, library=args.library)
            print(json.dumps({"records": records, "writes": False}, ensure_ascii=False, sort_keys=True))
            return 0
        preview = decision.plan_context(args.directory, library=args.library)
        if args.action == "preview":
            print(json.dumps({
                "approval": preview.subject,
                "diff": preview.diff,
                "rendered": preview.rendered,
                "writes": False,
            }, ensure_ascii=False, sort_keys=True))
            return 0
        if args.action == "approve":
            if not args.adr or not args.target:
                print("审批须提供 ADR 与目标状态", file=sys.stderr)
                return 1
            if not args.approver or not args.basis:
                print("审批须有依据", file=sys.stderr)
                return 1
            path = None
            for item in args.directory.iterdir():
                try:
                    number, _slug = decision.parse_adr_filename(item.name)
                except decision.DecisionError:
                    continue
                if f"ADR-{number:03d}" == args.adr:
                    path = item
                    break
            if path is None:
                print(f"无法唯一核实 ADR: {args.adr}", file=sys.stderr)
                return 1
            records = decision.scan_adrs(args.directory, library=args.library)
            current = next(item for item in records if item["id"] == args.adr)
            adr = decision.ADR(
                int(args.adr[4:]), current["slug"], current["decision"], current["status"],
                current["scope"], library=args.library,
            )
            subject = decision.transition_subject(adr, args.target, content=path.read_bytes())
            approval = _approval(subject, args.approver, args.basis, args.approved_at)
            decision.approve_transition(adr, args.target, content=path.read_bytes(), approval=approval)
            result = decision.apply_transition(
                args.directory, args.adr, args.target, library=args.library, approval=approval,
            )
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("重建台账须先预览并提供批准摘要", file=sys.stderr)
            return 1
        if not args.approver or not args.basis:
            print("审批须有依据", file=sys.stderr)
            return 1
        approval = _approval(args.approve, args.approver, args.basis, args.approved_at)
        changed = decision.apply_context(preview, approval=approval)
        print(json.dumps({"changed": changed, "writes": changed}, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
