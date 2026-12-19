#!/usr/bin/env python3
"""Thin sdx-test orchestration over Testing public APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.sdx import testing  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdx-test")
    parser.add_argument("action", choices=("validate", "coverage"))
    parser.add_argument("--file", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--prd", action="store_true")
    parser.add_argument("--asd", action="store_true")
    parser.add_argument("--function", action="store_true")
    parser.add_argument("--dsd", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "validate":
            if not args.file:
                print("validate 须提供 --file", file=sys.stderr)
                return 1
            result = testing.validate(args.file, strict=args.strict)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0 if result.get("ok") else 1
        result = testing.coverage_scope(
            has_prd=args.prd, has_asd=args.asd, has_function=args.function, has_dsd=args.dsd,
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
