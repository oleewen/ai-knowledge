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
        parser.add_argument("--lock", type=Path)
        parser.add_argument("--version")
        parser.add_argument("--meta", type=Path)
        parser.add_argument("--from", dest="external", type=Path, action="append")
        parser.add_argument("--packages")
        parser.add_argument("--approve")
        parser.add_argument("--allow-downgrade", action="store_true")
        args = parser.parse_args(argv)
        try:
            if args.lock is not None or args.version is not None:
                from modules.platform.distribution.installation import official

                if args.meta or args.external or (args.action == "apply" and not args.approve):
                    raise ValueError("正式版须独立选择，执行须批准")
                plan = official.install(
                    args.home, version=args.version, lockfile=args.lock,
                    names=args.packages.split(",") if args.packages is not None else None,
                    approval=args.approve if args.action == "apply" else None,
                    downgrade=args.allow_downgrade)
                print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
                return 0
            if args.external and (len(args.external) != 1 or args.meta or args.packages is not None):
                raise ValueError("外部来源须单独选择")
            request = source_install.Install(
                args.home, meta=args.meta, external=args.external[0] if args.external else None,
                packages=tuple(args.packages.split(",")) if args.packages is not None else ())
            plan = request.preview()
            if args.external:
                if args.action == "apply":
                    raise ValueError("外部来源需独立审核授权")
            else:
                from dev.testing.regression import Gate

                gate = Gate(args.meta or AGENT_ROOT.parent)
                original = plan["approval"]
                plan.update(gate.bind(original))
                if args.action == "apply":
                    if args.approve != plan["approval"]:
                        raise ValueError("计划或回归输入已变化，须重新预览")
                    if plan["downgrades"] and not args.allow_downgrade:
                        raise ValueError("须明确确认降级")
                    if args.home.samefile(Path.home()):
                        raise ValueError("仅限隔离目标")
                    evidence = gate.ensure(plan["regression"]["baseline"])

                    def verify(repo):
                        if repo.resolve() != gate.repo:
                            raise ValueError("源码位置已变化")
                        gate.recheck(evidence)
                        return evidence

                    request.apply(original, gate=verify, downgrade=args.allow_downgrade)
                    plan["regression"] = evidence
            print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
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
