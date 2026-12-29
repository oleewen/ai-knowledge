#!/usr/bin/env python3
"""Thin kn-extract orchestration over Extract and Overview public APIs."""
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
from modules.knowledge.authoring.production import extract  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _sources(values: list[str]) -> list:
    out = []
    for item in values:
        if item.startswith("inline:"):
            out.append(item.split(":", 1)[1])
        else:
            out.append(item)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-extract")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--overview", required=True)
    parser.add_argument("--sources", action="append", required=True)
    parser.add_argument("--strategy", default="hybrid", choices=("keyword", "semantic", "hybrid"))
    parser.add_argument("--target")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    overview_path = Path(args.overview)
    try:
        text = overview_path.read_bytes().decode()
        vocab = overview.read_vocabulary(text)
        if not vocab["keywords"]:
            print("缺少 Overview 词表", file=sys.stderr)
            return 1
        documents = extract.ingest(_sources(args.sources))
        plan = extract.extract(documents, vocab["keywords"], strategy=args.strategy)
        existing = [
            {"key": item.key, "text": item.text}
            for item in overview.parse_table(text).items
        ]
        batch = extract.map_to_target(plan, str(overview_path))
        retained = extract.retain_unrelated(existing, batch)
        payload = {
            "writes": False,
            "strategy": plan.strategy,
            "candidates": [{"key": c.key, "text": c.text, "source": c.source, "score": c.score} for c in plan.candidates],
            "retained": retained,
            "gaps": list(plan.gaps),
            "keywords": list(vocab["keywords"]),
        }
        if args.target and not overview.linked(text):
            raise ValueError("缺少目标链接表")
        if overview.linked(text):
            updated, payload["review"] = overview.append_entries(
                text, [(args.target, overview.marked(c.text)) for c in plan.candidates])
        payload["approval"] = _digest({
            "overview": str(overview_path.resolve()), "target": args.target, "baseline": text,
            "candidates": payload["candidates"],
            "strategy": plan.strategy,
        })
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve or args.approve != payload["approval"]:
            print("缺少批准摘要或摘要失配", file=sys.stderr)
            return 1
        if not overview.linked(text):
            table = overview.parse_table(text)
            incoming = []
            for candidate in plan.candidates:
                key = candidate.text.splitlines()[0].lstrip("# ").strip() or candidate.key
                incoming.append(overview.OverviewItem(key, candidate.text.replace("\n", " "), ("A",)))
            merged = overview.merge_delta(table.items, incoming) if incoming else table
            updated = overview.replace_table(text, merged)
        if updated != text:
            if overview_path.is_symlink() or overview_path.read_bytes() != text.encode():
                raise ValueError("overview 基线变化")
            overview_path.write_bytes(updated.encode())
        payload["writes"] = updated != text
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
