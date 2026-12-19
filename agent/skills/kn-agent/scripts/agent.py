#!/usr/bin/env python3
"""Thin kn-agent orchestration over Writing entry APIs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.core import writing  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-agent")
    parser.add_argument("action", choices=("locate", "preview", "apply", "validate"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--output", default="both", choices=("readme", "agents", "both"))
    parser.add_argument("--content")
    parser.add_argument("--readme-content")
    parser.add_argument("--agents-content")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        located = writing.locate_published_index(root)
        if args.action == "locate":
            print(json.dumps(located, ensure_ascii=False, sort_keys=True))
            return 0 if located["found"] else 1
        if args.action == "validate":
            report = writing.validate_entry_files(root, output=args.output)
            print(json.dumps(report, ensure_ascii=False, sort_keys=True))
            return 0 if report["errors"] == 0 else 1
        plan = writing.preview_entry_maintenance(root, output=args.output)
        if not located["found"]:
            print("缺索引时交接 kn-index，不代写索引", file=sys.stderr)
            print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
            return 1
        plan = dict(plan)
        plan["approval"] = _digest({"root": str(root), "output": args.output, "files": plan["files"]})
        if args.action == "preview":
            print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        if args.approve != plan["approval"]:
            print("批准摘要失配", file=sys.stderr)
            return 1
        contents = {}
        if args.output == "both":
            if not args.readme_content or not args.agents_content:
                print("both 模式须分别提供 README 与 AGENTS 内容", file=sys.stderr)
                return 1
            if args.readme_content == args.agents_content:
                print("README 与 AGENTS 须分别维护，不能写入同一段内容", file=sys.stderr)
                return 1
            contents = {"README.md": args.readme_content, "AGENTS.md": args.agents_content}
        else:
            if args.content is None:
                print("缺少写入内容", file=sys.stderr)
                return 1
            name = "README.md" if args.output == "readme" else "AGENTS.md"
            contents = {name: args.content}
        written = []
        for name in plan["files"]:
            (root / name).write_text(contents[name], encoding="utf-8")
            written.append(name)
        print(json.dumps({"writes": True, "files": written, "index": located["path"]}, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
