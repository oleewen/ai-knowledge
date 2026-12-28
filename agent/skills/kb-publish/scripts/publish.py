#!/usr/bin/env python3
"""Thin kb-publish orchestration over Publishing library APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.distribution import publishing  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kb-publish")
    parser.add_argument("action", choices=("list", "select", "preview", "apply"))
    parser.add_argument("--root")
    parser.add_argument("--source")
    parser.add_argument("--version")
    parser.add_argument("--commit")
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    source = args.source or args.root
    try:
        if args.action == "list":
            if not source:
                raise ValueError("列出发佈点须指定来源")
            print(json.dumps(publishing.list_library_publish_points(source), ensure_ascii=False, sort_keys=True))
            return 0
        if args.action == "select":
            if not source or not args.version:
                raise ValueError("选择发布点须指定来源和版本")
            point = publishing.select_library_publish_point(
                source, args.version, commit=args.commit, confirm=args.confirm)
            print(json.dumps(point, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.root or not args.version:
            raise ValueError("发布须指定根和版本")
        plan = publishing.preview_publish_library(args.root, version=args.version, source=source)
        payload = dict(plan)
        payload["approval"] = publishing.library_approval_digest(plan)
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        result = publishing.publish_library(
            args.root, version=args.version, source=source or args.root, approve=args.approve)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
