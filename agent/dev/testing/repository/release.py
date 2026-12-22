"""发行汇总：按既有公开入口汇总证据，不执行真实评测。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REQUIRED_CHECKS = ("full", "architecture", "install")


def _report(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def summarize(root: Path):
    """读取 Full、架构门禁与隔离安装结果。"""
    checks = {}
    for name in REQUIRED_CHECKS:
        report = _report(root / name / "report.json")
        checks[name] = dict(
            status="PASS" if report and report.get("complete")
            and not any(row.get("status") == "FAIL" for row in report.get("results", []))
            else "NOT_RUN",
            evidence=f"{name}/report.json",
        )
    allowed = all(checks[name]["status"] == "PASS" for name in REQUIRED_CHECKS)
    return dict(checks=checks, behavior_evidence="NOT_REQUIRED", release_allowed=allowed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = summarize(args.root)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if result["release_allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
