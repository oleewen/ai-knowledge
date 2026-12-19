#!/usr/bin/env python3
"""Thin doc-review orchestration over Writing quality rules. Read-only."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.core import writing  # noqa: E402
from modules.platform.validation import engine as validation_engine  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="doc-review")
    parser.add_argument("action", choices=("review",))
    parser.add_argument("--target", required=True)
    parser.add_argument("--category", default="A", choices=("A", "B", "C"))
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args(argv)
    target = Path(args.target)
    try:
        text = target.read_text(encoding="utf-8")
        report = writing.review_expression(text, path=str(target), category=args.category)
        report = dict(report)
        report["writes"] = False
        if args.validate:
            def title_check():
                title = writing.check_title(text.encode("utf-8"), args.category)
                if title:
                    return {"status": "fail", "location": str(target), "reason": ",".join(title)}
                return {"status": "pass", "location": str(target), "reason": ""}

            def expression_check():
                if not text.strip():
                    return {"status": "fail", "location": str(target), "reason": "空文档"}
                return {"status": "pass", "location": str(target), "reason": ""}

            def references_check():
                missing = writing.check_references(text, path=str(target))
                if missing:
                    return {"status": "fail", "location": str(target), "reason": ",".join(missing)}
                return {"status": "pass", "location": str(target), "reason": ""}

            machine = validation_engine.run_checks(
                {"root": str(target.parent), "required": ["title", "expression", "references"]},
                {
                    "title": title_check,
                    "expression": expression_check,
                    "references": references_check,
                },
            )
            report["machine"] = dict(report.get("machine") or {})
            report["machine"]["validation"] = machine
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, default=str))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
