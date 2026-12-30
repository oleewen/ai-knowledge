#!/usr/bin/env python3
"""Thin kn-index orchestration over Scanning, Navigation and Blocks."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.federation import check as federation_check  # noqa: E402
from modules.knowledge.indexing import navigation  # noqa: E402
from modules.knowledge.indexing import scanning  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["chapters"]:
        from modules.knowledge.authoring.production.build import chapters
        return chapters.main(argv[1:], ("index",))
    parser = argparse.ArgumentParser(prog="kn-index")
    parser.add_argument("action", choices=("scan", "preview", "apply", "advance"))
    parser.add_argument("--repo")
    parser.add_argument("--doc-root")
    parser.add_argument("--mode", default="full", choices=("full", "incremental"))
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--output")
    parser.add_argument("--kind", default="ordinary")
    parser.add_argument("--range", dest="index_range", default="ordinary")
    parser.add_argument("--guide")
    parser.add_argument("--body")
    parser.add_argument("--approve")
    parser.add_argument("--finished-ms", type=int)
    parser.add_argument("--coverage-ok", action="store_true")
    parser.add_argument("--links-ok", action="store_true")
    parser.add_argument("--blocks-ok", action="store_true")
    parser.add_argument("--scope-ok", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "scan":
            code, report = scanning.scan(
                args.repo, doc_root=args.doc_root, mode=args.mode, depth=args.depth,
                output=args.output, dry_run=True,
            )
            print(report)
            return code
        if args.action == "advance":
            guide = Path(args.guide)
            repo = Path(args.repo) if args.repo else guide.parent
            acceptance = scanning.verify_index_acceptance(
                guide, repo=repo, doc_root=args.doc_root, depth=args.depth,
            )
            scanning.advance_scan_baseline(
                guide, args.finished_ms,
                coverage_ok=acceptance["coverage_ok"],
                links_ok=acceptance["links_ok"],
                blocks_ok=acceptance["blocks_ok"],
                scope_ok=acceptance["scope_ok"],
                repo=repo,
                doc_root=args.doc_root,
                depth=args.depth,
            )
            print(json.dumps({
                "advanced": True,
                "finished_ms": args.finished_ms,
                "acceptance": acceptance,
            }, ensure_ascii=False))
            return 0
        template = navigation.select_index_template(args.kind)
        guide = Path(args.guide)
        creates_guide = not guide.is_file()
        existing = guide.read_text(encoding="utf-8") if guide.is_file() else template.read_text(encoding="utf-8")
        body = args.body if args.body is not None else template.read_text(encoding="utf-8")
        report = navigation.classify_map_update(existing, body)
        updated = navigation.preserve_entity_block(existing, body)
        plan = {
            "kind": args.kind,
            "range": args.index_range,
            "guide": str(guide),
            "template": str(template),
            "updated": updated,
            "report": report,
            "advances_scan_baseline": False,
            "writes": False,
            "creates_guide": creates_guide,
        }
        if args.index_range == "federation":
            root = Path(args.doc_root or args.repo or guide.parent)
            plan["federation"] = federation_check.check(root)
        plan["approval"] = _digest({"guide": str(guide), "kind": args.kind, "updated": updated})
        if args.action == "preview":
            payload = dict(plan)
            payload.pop("updated")
            payload["preview"] = updated
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str))
            return 0
        if not args.approve or args.approve != plan["approval"]:
            print("缺少批准摘要或摘要失配", file=sys.stderr)
            return 1
        guide.write_text(updated, encoding="utf-8")
        print(json.dumps({"writes": True, "guide": str(guide), "advances_scan_baseline": False, "created": creates_guide}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
