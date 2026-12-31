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

from modules.platform.distribution.installation import Install, official  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-install", allow_abbrev=False)
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--lock", type=Path)
    parser.add_argument("--version")
    parser.add_argument("--meta", type=Path)
    parser.add_argument("--from", dest="external", type=Path, action="append")
    parser.add_argument("--packages")
    parser.add_argument("--approve")
    parser.add_argument("--reviewed", action="store_true", help="确认已独立审核外部技能，仅用于 apply --from")
    parser.add_argument("--allow-downgrade", action="store_true")
    parser.add_argument("--activate-home", action="store_true", help="显式预览或批准当前源码向真实主目录安装")
    args = parser.parse_args(argv)
    if args.activate_home and (args.external or args.lock is not None or args.version is not None
                               or AGENT_ROOT.name != "agent" or not (Path(__file__).parent / "source_gate.py").is_file()):
        parser.error("--activate-home 仅适用于仓库源码")
    if args.reviewed and (args.action != "apply" or not args.external):
        parser.error("--reviewed 仅用于 apply --from")
    try:
        if args.lock is not None or args.version is not None:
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
        request = Install(
            args.home, meta=args.meta, external=args.external[0] if args.external else None,
            packages=tuple(args.packages.split(",")) if args.packages is not None else ())
        plan = request.preview()
        adapter = Path(__file__).resolve().with_name("source_gate.py")
        if args.external:
            if args.action == "apply":
                if not args.reviewed or not args.approve:
                    raise ValueError("外部来源需独立审核确认 --reviewed 和计划批准 --approve DIGEST")
                request.apply(args.approve, reviewed=args.reviewed, downgrade=args.allow_downgrade)
        elif AGENT_ROOT.name != "agent" or not adapter.is_file():
            # 安装副本仅展示内容摘要，执行前须在源码侧重新绑定回归输入。
            if args.action == "apply":
                raise ValueError("缺少回归门禁，请从源码重新预览并执行")
            plan["regression"] = {"ready": False, "reason": "仅预览，请从源码重新预览并执行"}
        else:
            import runpy

            bind_and_apply = runpy.run_path(str(adapter))["bind_and_apply"]
            bind_and_apply(request, plan, args, args.meta or AGENT_ROOT.parent)
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
