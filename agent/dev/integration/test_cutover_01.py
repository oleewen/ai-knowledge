"""任务 1：迁移矩阵基线与覆盖。夹具断言摘要失配、重复来源和缺失目标。

P10 已删除仓内 MIGRATION* 清单；本文件只保留 audit/load_rows 的夹具行为，
以及 DESIGN.md 摘要针（与 0c96e64f 验收的 104 单元设计一致）。
"""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from matrix import audit

REPO = Path(__file__).resolve().parents[3]
DESIGN_SHA256 = "e2bb1a09e63e9583aeebc689a1e3f4fe14173ddaf178c6624838122220d78057"


def _row(source: str, digest: str, targets: str, operation: str = "改写") -> dict[str, str]:
    return {
        "source": source,
        "sha256": digest,
        "operation": operation,
        "proposed_targets": targets,
        "decision_status": "已明确",
        "migration_checks": "夹具",
    }


class Cutover01FixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-01-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def test_changed_design_copy_returns_that_path(self):
        body = "# design fixture\n"
        self.write("agent/DESIGN.md", body)
        wrong = hashlib.sha256(b"other\n").hexdigest()
        findings = audit([_row("agent/DESIGN.md", wrong, "agent/DESIGN.md")], self.root)
        self.assertEqual(findings, ["agent/DESIGN.md"])

    def test_duplicate_source_and_missing_target(self):
        body = "keep\n"
        self.write("agent/KEEP.md", body)
        digest = hashlib.sha256(body.encode()).hexdigest()
        rows = [
            _row("agent/KEEP.md", digest, "agent/KEEP.md"),
            _row("agent/KEEP.md", digest, "agent/modules/missing-target.md"),
        ]
        findings = audit(rows, self.root)
        self.assertTrue(any(item.startswith("重复来源:") and "agent/KEEP.md" in item for item in findings))
        self.assertTrue(
            any(item.startswith("缺失目标:") and "agent/modules/missing-target.md" in item for item in findings)
        )
        self.assertNotIn("agent/KEEP.md", findings)

    def test_duplicate_source_also_reports_digest_when_bytes_drift(self):
        self.write("agent/KEEP.md", "after\n")
        rows = [
            _row("agent/KEEP.md", hashlib.sha256(b"before\n").hexdigest(), "agent/KEEP.md"),
            _row("agent/KEEP.md", hashlib.sha256(b"before\n").hexdigest(), "agent/KEEP.md"),
        ]
        findings = audit(rows, self.root)
        self.assertIn("重复来源: agent/KEEP.md", findings)
        self.assertIn("agent/KEEP.md", findings)

    def test_empty_source_row(self):
        findings = audit([_row("   ", "abc", "agent/DESIGN.md")], self.root)
        self.assertEqual(findings, ["缺失来源: (empty) row 1"])

    def test_clean_fixture_has_no_findings(self):
        body = "stable\n"
        self.write("agent/DESIGN.md", body)
        digest = hashlib.sha256(body.encode()).hexdigest()
        findings = audit([_row("agent/DESIGN.md", digest, "agent/DESIGN.md")], self.root)
        self.assertEqual(findings, [])


class Cutover01DesignPinTests(unittest.TestCase):
    def test_live_design_digest_matches_pin(self):
        actual = hashlib.sha256((REPO / "agent" / "DESIGN.md").read_bytes()).hexdigest()
        self.assertEqual(actual, DESIGN_SHA256)


if __name__ == "__main__":
    unittest.main()
