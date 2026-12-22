#!/usr/bin/env python3
"""Validate every Skill routing sample against the repository contract."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))

from discovery import validate_routing_contract  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--routing-contract", action="store_true",
                        help="校验全部 Skill 路由样本契约")
    args = parser.parse_args()
    errors = validate_routing_contract(args.repo)
    for error in errors:
        print(f"FAIL {error}")
    if not errors:
        print("PASS routing contract")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
