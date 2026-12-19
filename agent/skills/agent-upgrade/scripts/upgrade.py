#!/usr/bin/env python3
"""Thin upgrade orchestration: repo packages vs third-party sources."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.platform.distribution import installation, upgrade  # noqa: E402


def _names(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def _digest(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _run_cli(cli: Path, packages: list[str], state: dict) -> dict:
    completed = subprocess.run(
        [str(cli), *packages],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(detail or f"第三方 CLI 退出 {completed.returncode}")
    payload = {"lock": state.get("lock"), "stdout": completed.stdout, "packages": packages}
    try:
        parsed = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return payload
    if isinstance(parsed, dict):
        payload.update(parsed)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-upgrade")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--source-kind", choices=("repo", "third-party"), required=True)
    parser.add_argument("--source")
    parser.add_argument("--store")
    parser.add_argument("--packages", required=True)
    parser.add_argument("--approve")
    parser.add_argument("--cli")
    args = parser.parse_args(argv)
    names = _names(args.packages)
    try:
        if args.source_kind == "third-party":
            plan = {
                "operation": "upgrade",
                "source_kind": "third-party",
                "packages": names,
                "written": False,
            }
            plan["approval"] = _digest({k: plan[k] for k in plan if k != "approval"})
            if args.action == "preview":
                print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
                return 0
            if args.approve != plan["approval"]:
                print("计划已变化或未批准，请重新预览", file=sys.stderr)
                return 1
            if not args.cli:
                print("须先核实第三方 CLI，未执行写入", file=sys.stderr)
                return 1
            cli = Path(args.cli)
            if not cli.is_file():
                print(f"第三方 CLI 不可用: {cli}", file=sys.stderr)
                return 1
            result = upgrade.delegate_external(
                lambda state: _run_cli(cli, names, state),
                state={"lock": "original", "packages": names},
            )
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 1 if result.get("status") == "stopped" else 0

        if not args.source or not args.store:
            print("本仓升级须提供 --source 与 --store", file=sys.stderr)
            return 1
        source, store = Path(args.source), Path(args.store)
        plan = installation.preview("upgrade", source, store, names)
        payload = dict(plan)
        payload["source_kind"] = "repo"
        payload["approval"] = installation.approval_digest(plan)
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not args.approve:
            print("缺少批准摘要", file=sys.stderr)
            return 1
        result = installation.apply_environment("upgrade", source, store, names, args.approve)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
