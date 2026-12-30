#!/usr/bin/env python3
"""Thin kn-review orchestration over read-only Governance and related APIs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.authoring.authoring import governance  # noqa: E402
from modules.knowledge.federation import audit as federation_audit  # noqa: E402
from modules.knowledge.federation import check as federation_check  # noqa: E402
from modules.knowledge.instance import document  # noqa: E402
from modules.knowledge.ontology import cli  # noqa: E402
from modules.platform.validation import engine as validation_engine  # noqa: E402

_ONTOLOGY_OK = {"PASS", "NOT_APPLICABLE", "LAYER_CROSS"}
_COMPOSED_SCOPES = {"all", "instance", "federation", "ontology", "validation"}


def _issue(item: str, issue: str, basis: str) -> dict[str, str]:
    return {"item": item, "issue": issue, "basis": basis}


def _compose(root: Path, report: dict) -> dict:
    issues = list(report.get("issues") or [])
    basis = list(report.get("basis") or [])
    impact = list(report.get("impact") or [])
    suggestions = list(report.get("suggestions") or [])
    composed: dict = {}

    basis.append("instance")
    instance_findings = []
    knowledge = root / "knowledge"
    if knowledge.is_dir():
        for path in sorted(knowledge.rglob("*.md")):
            if path.is_file() and not path.is_symlink():
                inspected = document.inspect(path.read_text(encoding="utf-8"))
                rel = path.relative_to(root).as_posix()
                instance_findings.append({"path": rel, **inspected})
                if not inspected.get("ok"):
                    missing = inspected.get("missing") or []
                    detail = (
                        "缺少必填字段: " + ", ".join(missing)
                        if missing
                        else "; ".join(inspected.get("issues") or ["结构不完整"])
                    )
                    issues.append(_issue(rel, detail, "instance"))
                    impact.append(rel)
    composed["instance"] = instance_findings

    basis.append("federation")
    links = root / "knowledge-links.yaml"
    if links.is_file():
        try:
            fed = federation_check.check(root)
        except Exception as exc:
            fed = {"writes": False, "repaired": False, "findings": [
                {"name": "federation", "status": "unverified", "detail": str(exc)},
            ], "ok": False}
        composed["federation"] = fed
        for finding in fed.get("findings") or []:
            item = str(finding.get("name") or "federation")
            issues.append(_issue(
                item,
                f"{finding.get('status')}: {finding.get('detail')}",
                "federation",
            ))
            impact.append(item)
    else:
        composed["federation"] = {"writes": False, "findings": [], "ok": True, "checked": 0}

    basis.append("library")
    library_report = federation_audit.inspect(root)
    composed["library"] = library_report
    for finding in library_report.get("findings") or []:
        item = str(finding.get("path") or "library")
        issues.append(_issue(
            item,
            f"{finding.get('code')}: {finding.get('detail')}",
            "library",
        ))
        impact.append(item)

    basis.append("ontology")
    onto = cli.validate_docs(root)
    composed["ontology"] = onto
    status = str(onto.get("status") or "")
    if status.upper() not in _ONTOLOGY_OK:
        messages = onto.get("messages") or [status]
        issues.append(_issue("ontology", f"{status}: {messages[0] if messages else status}", "ontology"))
        impact.append("ontology")

    basis.append("validation")
    checks = governance.review_validators(root)
    validation = validation_engine.run_checks(
        {"root": str(root), "required": list(checks)},
        checks,
    )
    composed["validation"] = {"writes": False, "results": validation}
    for item in validation:
        if item.get("status") != "pass":
            location = str(item.get("location") or item.get("check") or "validation")
            issues.append(_issue(
                location,
                f"{item.get('check')}: {item.get('reason')}",
                "validation",
            ))
            impact.append(location)

    if issues and not suggestions:
        suggestions.append("先按报告裁决问题，再授权 kn-build 修订；审查本身不改文件")

    route_findings = list(library_report.get("findings") or [])
    for issue in issues:
        if issue.get("basis") == "library":
            continue
        text = str(issue.get("issue") or "")
        category = "human" if any(word in text.lower() for word in (
            "冲突", "conflict", "矛盾")) else "content"
        route_findings.append({
            "code": str(issue.get("basis") or "review"),
            "detail": text,
            "path": str(issue.get("item") or ""),
            "category": category,
        })

    report = dict(report)
    report["writes"] = False
    report["issues"] = issues
    report["basis"] = basis
    report["impact"] = impact
    report["suggestions"] = suggestions
    report["repairs"] = federation_audit.repairs(route_findings)
    report["composed"] = composed
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-review")
    parser.add_argument("action", choices=("review",))
    parser.add_argument("--root", required=True)
    parser.add_argument("--scope", default="facts")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        report = governance.review_knowledge(root, scope=args.scope)
        report = dict(report)
        report["writes"] = False
        report = _compose(root, report)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, default=str))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
