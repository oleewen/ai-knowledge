#!/usr/bin/env python3
"""Thin doc-revise orchestration over Authoring Revise public APIs."""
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
from modules.knowledge.authoring.maintenance import revise  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _changes(raw: str) -> dict[str, dict[str, str]]:
    data = json.loads(raw)
    return {str(path): {str(old): str(new) for old, new in mapping.items()} for path, mapping in data.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="doc-revise")
    parser.add_argument("action", choices=("discover", "preview", "apply"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--pattern")
    parser.add_argument("--files")
    parser.add_argument("--intent", default="term")
    parser.add_argument("--scope", default="")
    parser.add_argument("--changes", default="{}")
    parser.add_argument("--search", action="store_true")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if args.action == "discover":
            files = tuple(item.strip() for item in (args.files or "").split(",") if item.strip())
            found = revise.discover_related_files(root, pattern=args.pattern or "", files=files)
            payload = {
                "writes": False,
                "candidates": [
                    {"path": item.path, "reason": item.reason, "read_only": item.read_only}
                    for item in found
                ],
            }
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        kind = revise.classify(args.intent)
        scope = tuple(item.strip() for item in args.scope.split(",") if item.strip())
        changes = _changes(args.changes)
        handoff_paths = tuple(dict.fromkeys([*scope, *changes]))
        handoff = revise.fact_change_handoff(args.intent, handoff_paths)
        intent = revise.ReviseIntent(kind, scope)
        batches = revise.plan_batches(intent, changes)
        baseline = {}
        for relative in sorted(set(scope) | set(changes)):
            path = root / relative
            baseline[relative] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        payload = {
            "writes": False,
            "kind": kind,
            "handoff": handoff,
            "batches": [{"name": batch.name, "files": sorted(batch.changes)} for batch in batches],
            "search": bool(args.search),
            "baseline": baseline,
        }
        if scope:
            sample = root / scope[0]
            if sample.is_file():
                payload["title"] = list(writing.check_title(sample.read_bytes(), "A"))
        payload["approval"] = _digest({
            "root": str(root),
            "intent": kind,
            "scope": list(scope),
            "changes": changes,
            "baseline": baseline,
        })
        if handoff:
            print(f"领域事实变化交 {handoff}", file=sys.stderr)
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
        revise.require_search_not_write(
            search_authorized=bool(args.search),
            write_authorized=bool(args.authorized),
        )
        current = {}
        for relative in baseline:
            path = root / relative
            current[relative] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        baseline_ok = current == baseline
        for batch in batches:
            revise.apply_batch(
                batch, authorized=args.authorized, governed=True, baseline_ok=baseline_ok,
            )
            for relative, mapping in batch.changes.items():
                if relative not in scope:
                    continue
                path = root / relative
                original = path.read_text(encoding="utf-8")
                path.write_text(revise.apply_replacements(original, mapping), encoding="utf-8")
        result = dict(payload)
        result["writes"] = True
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
