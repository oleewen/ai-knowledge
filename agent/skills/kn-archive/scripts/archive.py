#!/usr/bin/env python3
"""Thin kn-archive orchestration over Archive, Overview and Handoff APIs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.authoring.authoring import handoff, overview  # noqa: E402
import settlement  # noqa: E402
from modules.knowledge.authoring.production import archive  # noqa: E402
from modules.knowledge.authoring.production.archive import stage  # noqa: E402
from modules.knowledge.instance import document  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _baseline(root: Path, chapter: str) -> str:
    target = root / chapter
    if not target.is_file():
        return ""
    _state, raw = document.snapshot(root, chapter)
    if overview.linked(raw.decode()):
        raise ValueError("不能通过旧章节计划改写 overview")
    return hashlib.sha256(raw).hexdigest()


def _change_plan(root: Path, chapter: str, content: str, baseline: str) -> handoff.ChangePlan:
    return handoff.ChangePlan(
        origin=str(root),
        action="archive",
        scope=(chapter,),
        baseline=((chapter, baseline),),
        changes=({"chapter": chapter, "content": content},),
        preconditions=("authorized", "governance_pass", "baseline_matches"),
        acceptance=("chapter-written",),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-archive")
    parser.add_argument("action", choices=("prepare", "stage-preview", "preview", "apply", "retry-settle"))
    parser.add_argument("--root")
    parser.add_argument("--chapter")
    parser.add_argument("--anchor")
    parser.add_argument("--content")
    parser.add_argument("--overview-key")
    parser.add_argument("--overview")
    parser.add_argument("--keys")
    parser.add_argument("--entry", action="append")
    parser.add_argument("--basis")
    parser.add_argument("--entity-id", default="")
    parser.add_argument("--fields", default="")
    parser.add_argument("--plan-id")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--governance-pass", action="store_true")
    parser.add_argument("--chapter-accepted", action="store_true")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        if args.action == "stage-preview":
            data = json.load(sys.stdin)
            plan = stage.preview(data.get("links", {}), data.get("references", []),
                                 verified=data.get("verified", []))
            facts = stage.reconcile(data.get("existing", []), data.get("incoming", []))
            plan["candidates"].extend(facts.pop("candidates"))
            plan.update(facts, writes=False)
            print(json.dumps(plan, ensure_ascii=False))
            return int(bool(plan["conflicts"]))
        if args.keys is not None or not args.root:
            raise ValueError("须指定库与原文计划，不支持按键结清")
        if args.action == "prepare":
            if not args.authorized or not args.governance_pass:
                raise ValueError("归档需要写入授权与治理通过")
            print(json.dumps(settlement.prepare(settlement.Repository(args.root), args), ensure_ascii=False))
            return 0
        root = Path(args.root).resolve()
        if args.action == "retry-settle" or args.basis or args.overview or args.entry or any(
                (parent / ".git").exists() for parent in (root, *root.parents)):
            if args.action not in ("apply", "retry-settle"):
                raise ValueError("Git 归档须先 prepare，按原文生成计划")
            print(json.dumps(settlement.finish(settlement.Repository(root), args), ensure_ascii=False))
            return 0
        if args.chapter_accepted or ".md#" in (args.overview_key or ""):
            raise ValueError("链接表归档需要 Git 快照")
        records: list[dict] = []
        fields = [item.strip() for item in args.fields.split(",") if item.strip()]
        structured = bool(args.entity_id and fields)
        if args.action == "preview":
            if not args.authorized or not args.governance_pass:
                print("归档需要写入授权与治理通过", file=sys.stderr)
                return 1
            baseline = _baseline(root, args.chapter)
            plan_obj = _change_plan(root, args.chapter, args.content or "", baseline)
            plan = {
                "chapter": args.chapter,
                "anchor": args.anchor,
                "content": args.content,
                "overview_key": args.overview_key,
                "entity_id": args.entity_id,
                "fields": fields,
                "baseline": baseline,
                "plan_id": plan_obj.plan_id,
                "writes": False,
            }
            plan["approval"] = _digest({k: plan[k] for k in plan if k != "writes"})
            handoff.persist_plan(root, plan_obj, approval=plan["approval"], preview=plan)
            print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.plan_id:
            print("apply 须加载已核验计划", file=sys.stderr)
            return 1
        record = handoff.load_plan_record(root, args.plan_id)
        carrier = record["plan"]
        if carrier.action != "archive" or carrier.origin != str(root):
            print("计划动作不是归档", file=sys.stderr)
            return 1
        preview_payload = record["preview"]
        planned_chapter = str((carrier.changes[0] if carrier.changes else {}).get("chapter") or (carrier.scope[0] if carrier.scope else ""))
        planned_content = str((carrier.changes[0] if carrier.changes else {}).get("content") or "")
        if args.chapter and args.chapter != planned_chapter:
            print("章节与已核验计划范围不符", file=sys.stderr)
            return 1
        if args.content is not None and args.content != planned_content:
            print("正文与已核验计划改动不符", file=sys.stderr)
            return 1
        preview_baseline = {path: digest for path, digest in carrier.baseline}
        current = {path: _baseline(root, path) for path in preview_baseline}
        matches = handoff.baseline_matches(preview_baseline, current)
        if not args.approve or args.approve != record["approval"]:
            print("缺少批准摘要或摘要失配", file=sys.stderr)
            return 1
        if not matches:
            print("基线已变化，拒绝写入", file=sys.stderr)
            return 1
        args.chapter = planned_chapter
        args.content = planned_content
        if preview_payload.get("anchor"):
            args.anchor = preview_payload.get("anchor")
        if preview_payload.get("overview_key"):
            args.overview_key = preview_payload.get("overview_key")

        def write_chapter(chapter, content):
            target = root / chapter
            encoded = (content or "").encode("utf-8")
            if target.exists():
                snapshot_state, raw = document.snapshot(root, chapter)
                text = raw.decode("utf-8")
                preview = document.preview_body(text, 0, len(raw), content or "")
                if preview.changed:
                    document.apply_preview(root, chapter, preview, snapshot_state)
            else:
                document.create(root, chapter, encoded)
            return True

        result = archive.archive_chapter(
            overview_key=args.overview_key,
            chapter=args.chapter,
            chapter_anchor=args.anchor,
            content=args.content,
            authorized=args.authorized,
            governance_pass=args.governance_pass,
            baseline_matches=matches,
            records=records,
            structured_change=structured,
            entity_id=args.entity_id,
            fields=fields,
            old={},
            target={"fields": fields},
            basis="verified-plan",
            affected_refs=[args.chapter],
            write_chapter=write_chapter,
        )
        status = archive.handoff_status(records, build_available=False)
        print(json.dumps({
            "accepted": result.accepted,
            "written": result.written,
            "handoff_open": status["open"] or structured,
            "started_build": status["started_build"],
            "next_action": "handoff",
            "plan_id": carrier.plan_id,
        }, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
