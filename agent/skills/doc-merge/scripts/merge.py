#!/usr/bin/env python3
"""Thin doc-merge orchestration over Authoring Merge public APIs."""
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
from modules.knowledge.authoring.maintenance import merge  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _resolutions(raw: str) -> list[merge.Resolution]:
    items = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        index_text, action = part.split(":", 1)
        items.append(merge.Resolution(int(index_text), action.strip()))
    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="doc-merge")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--resolutions", required=True)
    parser.add_argument("--approve")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--governance-pass", action="store_true")
    parser.add_argument("--gate-record")
    args = parser.parse_args(argv)
    try:
        resolutions = _resolutions(args.resolutions)
        plan = merge.preview_document_merge(args.source, args.target, resolutions)
        payload = dict(plan)
        payload["title"] = list(writing.check_title(Path(args.target).read_bytes(), "A"))
        payload["approval"] = _digest({
            "source": plan["source"],
            "target": plan["target"],
            "baseline": plan["baseline"],
            "resolutions": args.resolutions,
        })
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        if args.approve != payload["approval"]:
            print("批准摘要失配", file=sys.stderr)
            return 1
        gate = None
        if args.gate_record:
            gate = json.loads(Path(args.gate_record).read_text(encoding="utf-8"))
        result = merge.apply_document_merge(
            args.source,
            args.target,
            resolutions,
            authorized=args.authorized,
            baseline=plan["baseline"],
            gate=gate,
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
