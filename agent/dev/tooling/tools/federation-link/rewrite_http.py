#!/usr/bin/env python3
"""Rewrite a previously verified repository web base inside target knowledge."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent
REPO_ROOT = SKILL_SCRIPTS.parents[3]
_tools_candidates = (
    REPO_ROOT / "agent/dev/tooling/tools",
    REPO_ROOT / "agent/scripts/tools",
)
TOOLS_DIR = next((p for p in _tools_candidates if p.is_dir()), _tools_candidates[0])
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from knowledge_validation import links  # noqa: E402


def _rewrite(args: argparse.Namespace) -> int:
    old_base = links.web_base_from_repo(args.old_repository or "", args.old_doc_dir)
    new_base = links.web_base_from_repo(args.new_repository or "", args.new_doc_dir)
    if not old_base:
        print("旧 parent 无法推导 web_base，跳过 HTTP 改写", file=sys.stderr)
        return 0
    if old_base == new_base:
        print("web_base 未变，跳过 HTTP 改写", file=sys.stderr)
        return 0
    count = links.rewrite_web_base(Path(args.doc_root), old_base, new_base, dry_run=args.dry_run)
    print(f"web_base 替换文件数: {count}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="改写 knowledge-links 父仓 HTTP 前缀")
    parser.add_argument("--dry-run", action="store_true")
    subcommands = parser.add_subparsers(dest="command", required=True)
    rewrite = subcommands.add_parser("rewrite-http")
    rewrite.add_argument("--doc-root", required=True)
    rewrite.add_argument("--old-repository", default="")
    rewrite.add_argument("--old-path", required=True)
    rewrite.add_argument("--old-doc-dir", required=True)
    rewrite.add_argument("--new-repository", default="")
    rewrite.add_argument("--new-path", required=True)
    rewrite.add_argument("--new-doc-dir", required=True)
    rewrite.set_defaults(handler=_rewrite)
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
