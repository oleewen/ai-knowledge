#!/usr/bin/env python3
"""Thin kb-upgrade orchestration over the Upgrade knowledge profile."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.distribution import upgrade  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kb-upgrade")
    parser.add_argument("action", choices=("list", "preview", "apply", "accept"))
    parser.add_argument("--library")
    parser.add_argument("--source")
    parser.add_argument("--version")
    parser.add_argument("--commit", default="")
    parser.add_argument("--mode", choices=("full", "incremental"))
    parser.add_argument("--model-commit", default="")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        if args.action == "list":
            if not args.source:
                raise ValueError("列出发布点须指定来源")
            print(json.dumps(upgrade.list_library_publish_points(args.source), ensure_ascii=False, sort_keys=True))
            return 0
        if args.action == "accept":
            if not args.library or not args.approve:
                raise ValueError("验收须指定库和批准摘要")
            result = upgrade.accept_library_upgrade(args.library, approve=args.approve)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0
        if not all([args.library, args.source, args.version, args.mode]):
            raise ValueError("升级须指定库、来源、版本和模式")
        review = json.loads(args.review.read_text()) if args.review else None
        plan = upgrade.preview_library_upgrade(
            args.library, source=args.source, version=args.version,
            commit=args.commit, model_commit=args.model_commit, review=review,
            output=args.output, mode=args.mode)
        payload = dict(plan)
        payload["approval"] = upgrade.library_approval_digest(plan)
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        result = upgrade.apply_library_upgrade(
            args.library, source=args.source, version=args.version,
            commit=args.commit, model_commit=args.model_commit, review=review,
            output=args.output, mode=args.mode, approve=args.approve)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
