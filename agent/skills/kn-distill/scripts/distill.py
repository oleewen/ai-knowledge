#!/usr/bin/env python3
"""Thin kn-distill orchestration over Distill, Overview and Federation public APIs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.authoring.authoring import overview  # noqa: E402
from modules.knowledge.authoring.production import distill  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _candidate(raw: str) -> distill.DistillCandidate:
    key, text, layer, owner = raw.split("|", 3)
    return distill.DistillCandidate(key, text, layer, owner=owner)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-distill")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--doc", required=True)
    parser.add_argument("--target-layer", required=True)
    parser.add_argument("--source-layer", required=True)
    parser.add_argument("--candidate", action="append", default=[])
    parser.add_argument("--overview")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        scope = distill.attribution_scope(args.doc)
        candidates = [_candidate(item) for item in args.candidate]
        existing = {}
        table = None
        overview_text = ""
        if args.overview:
            overview_text = Path(args.overview).read_text(encoding="utf-8")
            table = overview.parse_table(overview_text)
            existing = {
                item.key: distill.DistillCandidate(item.key, item.text, args.source_layer)
                for item in table.items
            }
        plan = distill.compare(
            args.target_layer, args.source_layer, candidates, existing,
            scope=set(scope["owners"]), readable=bool(scope["readable"]),
        )
        payload = {
            "writes": False,
            "scope": list(plan.scope),
            "replace_keys": list(plan.replace_keys),
            "preserved_keys": list(plan.preserved_keys),
            "gaps": list(plan.gaps),
            "writable": plan.writable,
            "owners": scope["owners"],
        }
        payload["approval"] = _digest({k: payload[k] for k in ("scope", "replace_keys", "preserved_keys")})
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not plan.writable:
            print("覆盖不完整，拒绝写入", file=sys.stderr)
            return 1
        if not args.approve or args.approve != payload["approval"]:
            print("缺少批准摘要或摘要失配", file=sys.stderr)
            return 1
        if not args.overview or table is None:
            print("缺少 overview 写入目标", file=sys.stderr)
            return 1
        by_key = {item.key: item for item in candidates}
        incoming = []
        for key in plan.replace_keys:
            candidate = by_key[key]
            incoming.append(overview.OverviewItem(key, candidate.text, ("U",) if key in existing else ("A",)))
        merged = overview.merge_delta(table.items, incoming) if incoming else table
        updated = overview.replace_table(overview_text, merged)
        Path(args.overview).write_text(updated, encoding="utf-8")
        print(json.dumps({**payload, "writes": True}, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
