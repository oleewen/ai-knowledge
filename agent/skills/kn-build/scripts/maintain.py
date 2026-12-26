#!/usr/bin/env python3
"""Explicit application maintenance. JSON on stdout."""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from modules.knowledge.authoring.production import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "inspect", "federate", "freshness", "impact", "archive"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--apply", metavar="PREVIEW_SHA256")
    parser.add_argument("--app")
    parser.add_argument("--docs", type=Path, default=Path("."))
    parser.add_argument("--review", type=Path)
    parser.add_argument("--mode", choices=["incremental", "targeted", "full", "readonly"])
    parser.add_argument("--target", action="append", help="定向复核的实体完整 ID，可重复")
    args = parser.parse_args()
    if args.action != "impact" and (args.mode or args.target):
        parser.error("--mode 和 --target 仅用于 impact")
    try:
        root = args.root.resolve()
        if args.action in ("freshness", "impact") and args.apply is not None:
            raise ValueError("时效查询和影响分析只读")
        if args.action == "federate" and args.app and args.review and not args.plan and args.apply is None:
            report = build.application.federate(root, args.app, args.docs, args.review)
        elif args.action == "freshness" and args.app and args.review and not args.plan and args.apply is None:
            from modules.knowledge.authoring.production.build import freshness
            report = freshness.compare(root, args.app, args.review)
        elif args.action == "impact" and args.app and args.review and not args.plan and args.apply is None:
            from modules.knowledge.authoring.production.build import impact
            report = impact.preview(root, args.app, args.review,
                                    mode=args.mode or "incremental", targets=args.target or ())
        elif args.action == "archive" and args.app and args.review and args.plan:
            from modules.knowledge.authoring.production.build import batch
            report = batch.archive_batch(root, args.app, args.review, args.plan, args.apply)
        elif args.review:
            parser.error("--review 仅用于 federate、freshness、impact 或 archive --plan FILE")
        elif args.action == "init" and args.plan and not args.app:
            report = build.application.initialize(root, args.plan, args.apply)
        elif args.action == "inspect" and args.app and not args.plan and args.apply is None:
            report = build.application.inspect(root, args.app)
        else:
            parser.error("init --plan FILE [--apply TOKEN] | inspect --app ID | federate --app ID --review FILE [--docs DIR]")
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return int(report.get("blocked", False))


if __name__ == "__main__":
    sys.exit(main())
