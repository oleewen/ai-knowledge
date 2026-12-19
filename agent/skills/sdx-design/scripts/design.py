#!/usr/bin/env python3
"""Thin sdx-design orchestration over Design and Architecture consumption APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.sdx import design  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdx-design")
    parser.add_argument("action", choices=("validate", "consume"))
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "validate":
            result = design.validate(args.file, strict=args.strict)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 0 if result.get("ok") else 1
        if not args.baseline:
            print("正式详设须提供规约基线", file=sys.stderr)
            return 1
        result = design.consume_specs(args.file, args.baseline)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
