#!/usr/bin/env python3
"""Thin sdx-review orchestration over Shared review APIs. Read-only."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.sdx.shared import review_delivery  # noqa: E402


def _artifacts(values: list[str]) -> dict[str, Path]:
    parsed = {}
    for item in values:
        name, _sep, raw = item.partition("=")
        if not name or not raw:
            raise ValueError("产物须为 NAME=PATH")
        parsed[name] = Path(raw)
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdx-review")
    parser.add_argument("action", choices=("review",))
    parser.add_argument("--handoff-target", required=True)
    parser.add_argument("--artifact", action="append", default=[])
    parser.add_argument("--required", required=True)
    args = parser.parse_args(argv)
    try:
        report = review_delivery(
            artifacts=_artifacts(args.artifact),
            handoff_target=args.handoff_target,
            required=[part.strip() for part in args.required.split(",") if part.strip()],
        )
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
