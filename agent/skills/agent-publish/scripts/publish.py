#!/usr/bin/env python3
"""Thin local combination publishing over the Publishing public API."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.platform.distribution import publishing  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-publish")
    parser.add_argument("action", choices=("plan", "preview", "apply"))
    parser.add_argument("--record", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--meta", type=Path, default=AGENT_ROOT.parent)
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        record = json.loads(Path(args.record).read_text(encoding="utf-8"))
        plan = publishing.release_plan(record["previous"], record["packages"])
        output = Path(args.output)
        if args.action != "plan":
            from dev.testing.regression import Gate

            gate = Gate(args.meta)
            binding = gate.bind([record, plan, str(output.resolve())])
            if args.action == "preview":
                print(json.dumps(dict(plan, **binding), ensure_ascii=False, sort_keys=True))
                return 0
            if args.approve != binding["approval"]:
                raise ValueError("发布输入已变化，须重新预览")
            evidence = gate.ensure(binding["regression"]["baseline"])
            if json.loads(Path(args.record).read_text(encoding="utf-8")) != record:
                raise ValueError("发布记录已变化，须重新预览")
            gate.recheck(evidence)
        output.mkdir(parents=True, exist_ok=True)
        (output / "plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
