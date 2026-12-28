#!/usr/bin/env python3
"""Thin removal orchestration; shared dependencies stay with remaining roots."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.platform.distribution.installation import managed  # noqa: E402


def _request(roots: list[dict], raw: str) -> managed.Remove:
    selected = []
    for part in raw.split(","):
        name = part.strip()
        matches = [(row["kind"], row["name"]) for row in roots
                   if name in (row["name"], f"{row['kind']}:{row['name']}")]
        if not matches:
            raise ValueError(f"只能移除显式根：{name!r}")
        if len(matches) > 1:
            raise ValueError(f"同名根请指定 module:{name} 或 skill:{name}")
        selected.append(matches[0])
    return managed.Remove(tuple(selected))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-remove", allow_abbrev=False)
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--packages", required=True)
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        state = managed.read(args.home) or {}
        lock = state.get("lock", {})
        request = _request(lock.get("roots", []), args.packages)
        if args.action == "preview":
            plan = managed.preview(args.home, request)
        else:
            if not args.approve:
                raise ValueError("缺少批准摘要")
            plan = managed.apply(args.home, request, args.approve)
        remaining = (plan.environment or {}).get("lock", {})
        before = {(row["kind"], row["name"]) for row in lock.get("packages", [])}
        after = {(row["kind"], row["name"]) for row in remaining.get("packages", [])}
        counts = Counter(name for _, name in before | after)

        def label(kind: str, name: str) -> str:
            return f"{kind}:{name}" if counts[name] > 1 else name

        payload = dict(
            approval=plan.digest, changes=sorted(plan.changes),
            removed_roots=sorted({f"{kind}:{name}" for kind, name in request.roots}),
            roots=remaining.get("roots", []),
            removed=sorted(label(*package) for package in before - after),
            retained=sorted(label(*package) for package in after),
            protected=plan.protected, retire=plan.retire, residuals=plan.residuals,
        )
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
