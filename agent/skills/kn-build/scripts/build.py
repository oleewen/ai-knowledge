#!/usr/bin/env python3
"""Thin kn-build orchestration over Build, Instance and Navigation APIs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.authoring.authoring import handoff  # noqa: E402
from modules.knowledge.authoring.production import build  # noqa: E402
from modules.knowledge.indexing import navigation  # noqa: E402
from modules.knowledge.instance import document  # noqa: E402


def _digest(root: Path, relative: str) -> str:
    target = root / relative
    if not target.is_file():
        return ""
    _state, raw = document.snapshot(root, relative)
    return hashlib.sha256(raw).hexdigest()


def _content_digest(content: str) -> str:
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()


def _source_baseline_matches(root: Path, source: handoff.ChangePlan) -> bool:
    """Accept the pre-archive chapter digest or the archived chapter content."""
    source_current = {path: _digest(root, path) for path, _digest_value in source.baseline}
    if handoff.baseline_matches(dict(source.baseline), source_current):
        return True
    change = source.changes[0] if source.changes else {}
    chapter = str(change.get("chapter") or (source.scope[0] if source.scope else ""))
    if not chapter:
        return False
    archived = str(change.get("content") or "")
    return _digest(root, chapter) == _content_digest(archived)


def _load_verified_plan(root: Path, plan_id: str) -> dict:
    record = handoff.load_plan_record(root, plan_id)
    carrier = record["plan"]
    current = {path: _digest(root, path) for path, _digest_value in carrier.baseline}
    if not handoff.baseline_matches(dict(carrier.baseline), current):
        raise build.ProductionError("基线已变化，拒绝写入")
    source_plan_id = ""
    if carrier.changes:
        source_plan_id = str(carrier.changes[0].get("source_plan") or "")
    if source_plan_id:
        source = handoff.load_plan(root, source_plan_id)
        if not _source_baseline_matches(root, source):
            raise build.ProductionError("基线已变化，拒绝写入")
    return record


def _build_plan(root: Path, path: str, content: str, source_plan_id: str, baseline: str) -> handoff.ChangePlan:
    return handoff.ChangePlan(
        origin=str(root),
        action="build",
        scope=(path,),
        baseline=((path, baseline),),
        changes=({"path": path, "content": content, "source_plan": source_plan_id},),
        preconditions=("authorized", "governance_pass", "baseline_matches"),
        acceptance=("entity-written",),
    )


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["chapters"]:
        from modules.knowledge.authoring.production.build import chapters
        return chapters.main(argv[1:])
    parser = argparse.ArgumentParser(prog="kn-build")
    parser.add_argument("action", choices=("preview", "apply", "retract", "delete", "nav"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--path")
    parser.add_argument("--content")
    parser.add_argument("--chapter")
    parser.add_argument("--anchor")
    parser.add_argument("--plan-id")
    parser.add_argument("--selected", action="store_true")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--conflicts-closed", action="store_true")
    parser.add_argument("--governance-pass", action="store_true")
    parser.add_argument("--existing", action="store_true")
    parser.add_argument("--approve")
    parser.add_argument("--retract-authorized", action="store_true")
    parser.add_argument("--delete-authorized", action="store_true")
    parser.add_argument("--dependencies-verified", action="store_true")
    parser.add_argument("--bundle", default="application")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if args.action == "retract":
            result = build.retract_entity(
                root, args.path or "", retract_authorized=args.retract_authorized,
            )
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0
        if args.action == "delete":
            result = build.delete_entity(
                root, args.path or "",
                dependencies_verified=args.dependencies_verified,
                delete_authorized=args.delete_authorized,
            )
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0
        if args.action == "nav":
            rows = navigation.load_entity_navigation_rows(root)
            contribution = build.navigation_contribution(rows, coverage=args.bundle)
            block = navigation.render_entity_index_block(root, args.bundle, entities=rows)
            guide = root / "INDEX-GUIDE.md"
            existing = guide.read_text(encoding="utf-8")
            patched = navigation.patch_index_guide(existing, block)
            guide.write_text(patched, encoding="utf-8")
            print(json.dumps({**contribution, "patched": True}, ensure_ascii=False, sort_keys=True))
            return 0
        target = root / (args.path or "")
        exists = target.is_file()
        loaded_plan_id = ""
        source_plan_id = ""
        planned_path = args.path or ""
        planned_content = args.content or ""
        stored_approval = ""
        if args.chapter:
            build.build_from_archived_chapter(
                args.chapter, args.anchor or "",
                existing_entity=args.path if exists else None,
                selected=args.selected,
                conflicts_closed=args.conflicts_closed,
                authorized=args.authorized,
            )
        elif args.plan_id:
            record = _load_verified_plan(root, args.plan_id)
            carrier = record["plan"]
            if carrier.action == "build":
                change = carrier.changes[0] if carrier.changes else {}
                planned_path = str(change.get("path") or (carrier.scope[0] if carrier.scope else ""))
                planned_content = str(change.get("content") or "")
                source_plan_id = str(change.get("source_plan") or "")
                stored_approval = record["approval"]
                if args.path and args.path != planned_path:
                    raise build.ProductionError("实体路径与已核验计划范围不符")
                if args.content is not None and args.content != planned_content:
                    raise build.ProductionError("正文与已核验计划改动不符")
                if args.action == "apply" and args.approve != stored_approval:
                    raise build.ProductionError("批准摘要不是 preview 摘要")
                loaded_plan_id = carrier.plan_id
            elif carrier.action == "archive":
                if args.action == "apply":
                    raise build.ProductionError("apply 须加载构建预览计划")
                source_plan_id = carrier.plan_id
            else:
                raise build.ProductionError("计划动作不受支持")
        elif not exists:
            raise build.ProductionError("新建实体须来自已核验计划或已选归档章节")
        elif exists and not args.governance_pass:
            raise build.ProductionError("定向维护须重新确认治理结论")
        plan = build.preview_entity_write(
            root, planned_path, content=planned_content,
            authorized=args.authorized,
            conflicts_closed=args.conflicts_closed,
            existing=(root / planned_path).is_file(),
            governance_pass=args.governance_pass,
        )
        if source_plan_id and not loaded_plan_id:
            build_plan = _build_plan(
                root, planned_path, planned_content, source_plan_id, str(plan.get("baseline") or ""),
            )
            plan = dict(plan)
            plan["plan_id"] = build_plan.plan_id
            plan["source_plan_id"] = source_plan_id
            handoff.persist_plan(root, build_plan, approval=plan["approval"], preview=plan)
            loaded_plan_id = build_plan.plan_id
        elif loaded_plan_id:
            plan = dict(plan)
            plan["plan_id"] = loaded_plan_id
            if source_plan_id:
                plan["source_plan_id"] = source_plan_id
        if args.action == "preview":
            payload = dict(plan)
            payload["writes"] = False
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if stored_approval and args.approve != stored_approval:
            raise build.ProductionError("批准摘要不是 preview 摘要")
        result = build.apply_entity_write(root, plan, approve=args.approve or "")
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
