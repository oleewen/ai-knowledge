#!/usr/bin/env python3
"""Thin doc-simplify orchestration over Writing simplify APIs."""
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
    parser = argparse.ArgumentParser(prog="doc-simplify")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--target", required=True)
    parser.add_argument("--proposed", required=True)
    parser.add_argument("--approve")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--semantic-authorized", action="store_true")
    parser.add_argument("--dedup", action="store_true")
    parser.add_argument("--citation-confirmed", action="store_true")
    args = parser.parse_args(argv)
    target = Path(args.target)
    proposed_path = Path(args.proposed)
    try:
        if args.dedup:
            writing.require_citation_source(confirmed=args.citation_confirmed)
        original = target.read_text(encoding="utf-8")
        proposed = proposed_path.read_text(encoding="utf-8")
        baseline = hashlib.sha256(original.encode("utf-8")).hexdigest()
        plan = writing.preview_simplify(
            original, proposed, semantic_authorized=args.semantic_authorized,
        )
        payload = dict(plan)
        payload["baseline"] = baseline
        payload["approval"] = _digest({
            "target": str(target),
            "proposed": proposed,
            "protected": plan["protected"],
            "baseline": baseline,
        })
        if not plan["ok"]:
            print("表达修订必须保留事实、例外和编号", file=sys.stderr)
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 1
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        if args.approve != payload["approval"]:
            print("批准摘要失配", file=sys.stderr)
            return 1
        current = hashlib.sha256(target.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
        if current != baseline:
            print("基线已变化，拒绝写入", file=sys.stderr)
            return 1
        written = writing.apply_simplify(
            original,
            proposed,
            authorized=args.authorized,
            semantic_authorized=args.semantic_authorized,
        )
        target.write_text(written, encoding="utf-8")
        result = dict(payload)
        result["writes"] = True
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
