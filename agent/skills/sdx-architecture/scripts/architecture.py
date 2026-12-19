#!/usr/bin/env python3
"""Thin sdx-architecture orchestration over Architecture public APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.sdx import architecture  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdx-architecture")
    parser.add_argument("action", choices=("validate", "snapshot", "deliver"))
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "validate":
            result = architecture.validate_asd(args.file, strict=args.strict)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0 if result.get("ok") else 1
        if args.action == "snapshot":
            result = architecture.design_snapshot(args.file)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.baseline:
            print("正式交付须提供基线", file=sys.stderr)
            return 1
        result = architecture.check_formal_delivery(args.file, args.baseline)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
