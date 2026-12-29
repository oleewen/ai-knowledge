#!/usr/bin/env python3
"""Thin kb-install orchestration over Installation library APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.distribution import installation  # noqa: E402


def _path_config(args: argparse.Namespace) -> dict[str, str]:
    return {
        "repo_dir": args.repo_dir,
        "doc_dir": args.doc_dir,
        "agent_root": args.agent_root,
        "agent_dir": args.agent_dir,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kb-install")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--target", required=True)
    parser.add_argument("--identity", required=True)
    parser.add_argument("--layer", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--repo-dir", required=True)
    parser.add_argument("--doc-dir", default="docs")
    parser.add_argument("--agent-root", required=True)
    parser.add_argument("--agent-dir", default=".agents")
    parser.add_argument("--seed", action="store_true")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    kwargs = {
        "identity": args.identity,
        "layer": args.layer,
        "source": args.source,
        "path_config": _path_config(args),
    }
    try:
        preview = installation.preview_seed_library if args.seed else installation.preview_initialize_library
        plan = preview(args.target, **kwargs)
        payload = dict(plan)
        payload["approval"] = installation.approval_digest(plan)
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        apply = installation.seed_library if args.seed else installation.initialize_library
        result = apply(args.target, approve=args.approve, **kwargs)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
