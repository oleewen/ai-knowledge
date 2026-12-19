#!/usr/bin/env python3
"""Thin kn-tag orchestration over Tag and Overview public APIs."""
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
from modules.knowledge.authoring.maintenance import tag  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-tag")
    parser.add_argument("action", choices=("discover", "preview", "apply"))
    parser.add_argument("--file", required=True)
    parser.add_argument("--keywords", required=True)
    parser.add_argument("--corpus", action="append", default=[])
    parser.add_argument("--selected")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    path = Path(args.file)
    try:
        text = path.read_text(encoding="utf-8")
        corpus = args.corpus or [text]
        seeds = _split(args.keywords)
        candidates = tag.discover_candidates(corpus, seeds)
        payload = {
            "candidates": [{"term": item.term, "count": item.count} for item in candidates],
            "writes": False,
            "vocabulary": overview.read_vocabulary(text),
        }
        if args.action == "discover":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        chosen = tag.select_keywords(candidates, selected=_split(args.selected))
        block = tag.render_vocabulary_block(tag.Vocabulary(chosen))
        updated = tag.apply_tag_update(text, appendices=block)
        if not tag.third_column_intact(text, updated):
            print("标记更新不得改第三列", file=sys.stderr)
            return 1
        payload.update({"selected": list(chosen), "updated": updated})
        payload["approval"] = _digest({"file": str(path), "selected": list(chosen), "updated": updated})
        if args.action == "preview":
            preview = dict(payload)
            preview.pop("updated")
            print(json.dumps(preview, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve or args.approve != payload["approval"]:
            print("缺少批准摘要或摘要失配", file=sys.stderr)
            return 1
        path.write_text(updated, encoding="utf-8")
        print(json.dumps({"writes": True, "selected": list(chosen)}, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
