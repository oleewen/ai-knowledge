#!/usr/bin/env python3
"""Compatibility entry: candidate scan lives in knowledge/indexing/scanning."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[3]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.indexing import scanning  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--doc-root", type=Path, required=True)
    parser.add_argument("--mode", choices=("full", "incremental"), required=True)
    parser.add_argument("--depth", type=int, choices=(1, 2, 3), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--since")
    parser.add_argument("--rewrite", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        code, report = scanning.scan(
            args.repo,
            doc_root=args.doc_root,
            mode=args.mode,
            depth=args.depth,
            output=args.output,
            since=args.since,
            rewrite=args.rewrite,
            dry_run=args.dry_run,
        )
        print(report)
        return code
    except (OSError, ValueError, OverflowError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
