#!/usr/bin/env python3
"""Thin install orchestration over Installation public environment APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.platform.distribution import installation  # noqa: E402


def _names(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not any(a.split("=")[0] == "--source" for a in argv):
        from modules.platform.distribution.installation import source_install

        parser = argparse.ArgumentParser(prog="agent-install", allow_abbrev=False)
        parser.add_argument("action", choices=("preview", "apply"))
        parser.add_argument("--home", type=Path, default=Path.home())
        parser.add_argument("--meta", type=Path)
        parser.add_argument("--from", dest="external", type=Path, action="append")
        parser.add_argument("--packages")
        parser.add_argument("--approve")
        args = parser.parse_args(argv)
        try:
            if args.action == "apply":
                raise ValueError("正式执行关闭，等待回归门禁接入")
            if args.external and (len(args.external) != 1 or args.meta or args.packages is not None):
                raise ValueError("外部来源须单独选择")
            request = source_install.Install(
                args.home, meta=args.meta, external=args.external[0] if args.external else None,
                packages=tuple(args.packages.split(",")) if args.packages is not None else ())
            print(json.dumps(request.preview(), ensure_ascii=False, sort_keys=True))
            return 0
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            return 1

    parser = argparse.ArgumentParser(prog="agent-install", allow_abbrev=False)
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--source", required=True)
    parser.add_argument("--store", required=True)
    parser.add_argument("--packages", required=True)
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    names = _names(args.packages)
    source, store = Path(args.source), Path(args.store)
    try:
        plan = installation.preview("install", source, store, names)
        payload = dict(plan)
        payload["approval"] = installation.approval_digest(plan)
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        result = installation.apply_environment("install", source, store, names, args.approve)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:  # fail closed, no partial success claim
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
