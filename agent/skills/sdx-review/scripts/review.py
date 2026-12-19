#!/usr/bin/env python3
"""Thin sdx-review orchestration over Shared, Decision and Validation. Read-only."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.platform.validation import engine as validation_engine  # noqa: E402
from modules.sdx import decision  # noqa: E402
from modules.sdx.shared import review_delivery  # noqa: E402

_DEFAULT_CHECKS = ("coverage", "baseline", "decisions")


def _artifacts(values: list[str]) -> dict[str, Path]:
    parsed = {}
    for item in values:
        name, _sep, raw = item.partition("=")
        if not name or not raw:
            raise ValueError("产物须为 NAME=PATH")
        parsed[name] = Path(raw)
    return parsed


def _load_baseline(path: Path | None) -> dict | None:
    if path is None:
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("基线须为 JSON 对象")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdx-review")
    parser.add_argument("action", choices=("review",))
    parser.add_argument("--handoff-target", required=True)
    parser.add_argument("--artifact", action="append", default=[])
    parser.add_argument("--required", required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--decisions", type=Path)
    parser.add_argument("--library")
    parser.add_argument("--check", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        artifacts = _artifacts(args.artifact)
        required = [part.strip() for part in args.required.split(",") if part.strip()]
        baseline = _load_baseline(args.baseline)
        report = review_delivery(
            artifacts=artifacts,
            handoff_target=args.handoff_target,
            required=required,
            baseline=baseline,
        )
        checks = tuple(args.check) if args.check else _DEFAULT_CHECKS
        incomplete = list(report.get("incomplete") or [])
        composed: dict[str, object] = {}

        def coverage_check():
            if report["gaps"] or report["unverifiable"]:
                return {"status": "fail", "location": args.handoff_target, "reason": "覆盖缺口"}
            return {"status": "pass", "location": args.handoff_target, "reason": ""}

        def baseline_check():
            if "baseline" in (report.get("incomplete") or []) or any(
                str(item).startswith("baseline:") for item in (report.get("incomplete") or [])
            ):
                return {"status": "incomplete", "location": "", "reason": "缺少基线"}
            if report.get("drift"):
                return {
                    "status": "fail",
                    "location": ",".join(report["drift"]),
                    "reason": "基线漂移",
                }
            return {"status": "pass", "location": "", "reason": ""}

        def _adrs_from_records(records):
            items = []
            for rec in records:
                identity = str(rec.get("id") or "")
                number = int(identity.split("-", 1)[1])
                items.append(
                    decision.ADR(
                        number,
                        str(rec.get("slug") or ""),
                        str(rec.get("decision") or rec.get("title") or ""),
                        str(rec.get("status") or ""),
                        str(rec.get("scope") or ""),
                        library=str(rec.get("library") or args.library or ""),
                    )
                )
            return items

        def decisions_check():
            if args.decisions is None or not args.library:
                return {"status": "incomplete", "location": "", "reason": "缺少决策检查输入"}
            records = decision.scan_adrs(args.decisions, library=args.library)
            pairs = decision.find_conflicts(_adrs_from_records(records))
            conflicts = [
                {
                    "left": f"{first.library}/{first.identity}",
                    "right": f"{second.library}/{second.identity}",
                    "topic": first.slug or first.title,
                }
                for first, second in pairs
            ]
            preview = None
            preview_error = ""
            try:
                preview = decision.preview_context(args.decisions, library=args.library)
            except decision.DecisionError as exc:
                preview_error = str(exc)
            composed["decisions"] = {
                "records": records,
                "preview": preview,
                "conflicts": conflicts,
                "writes": False,
            }
            if conflicts:
                return {
                    "status": "fail",
                    "location": str(args.decisions),
                    "reason": "决策冲突",
                }
            if preview_error:
                return {
                    "status": "incomplete",
                    "location": str(args.decisions),
                    "reason": preview_error,
                }
            return {"status": "pass", "location": str(args.decisions), "reason": ""}

        available = {
            "coverage": coverage_check,
            "baseline": baseline_check,
            "decisions": decisions_check,
        }
        selected = {name: available[name] for name in checks if name in available}
        aggregated = validation_engine.validate(
            {"required": list(checks)},
            selected,
        )
        for item in aggregated["checks"]:
            if item["status"] in {"incomplete", "not_run", "unverified"}:
                name = item["check"]
                if name not in incomplete:
                    incomplete.append(name)
        report = dict(report)
        report["incomplete"] = incomplete
        report["checks"] = {item["check"]: item for item in aggregated["checks"]}
        report["composed"] = composed
        report["validation"] = {
            "status": aggregated["status"],
            "exit_code": aggregated["exit_code"],
            "writes": False,
        }
        conflicts = []
        if "decisions" in composed:
            conflicts = list(composed["decisions"].get("conflicts") or [])
        report["conflicts"] = conflicts
        failed = any(item["status"] == "fail" for item in aggregated["checks"])
        if (
            incomplete
            or report.get("drift")
            or report["gaps"]
            or report["unverifiable"]
            or conflicts
            or failed
        ):
            report["conclusions"] = ["incomplete"]
            if "decisions" in incomplete and "补齐缺失检查后再判定交接就绪" not in report["suggestions"]:
                report["suggestions"] = list(report["suggestions"]) + ["补齐缺失检查后再判定交接就绪"]
            if conflicts and "裁决冲突决策后再判定交接就绪" not in report["suggestions"]:
                report["suggestions"] = list(report["suggestions"]) + ["裁决冲突决策后再判定交接就绪"]
            if conflicts:
                report["impact"] = list(report.get("impact") or []) + [
                    item["left"] for item in conflicts
                ] + [item["right"] for item in conflicts]
        if "decisions" in composed:
            report["evidence"] = list(report["evidence"]) + [
                str(args.decisions / item["path"]) for item in composed["decisions"]["records"]
            ]
        report["writes"] = False
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, default=str))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
