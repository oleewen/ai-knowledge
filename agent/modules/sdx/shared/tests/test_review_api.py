"""Public Shared read-only delivery review API."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from modules.sdx.shared import review_delivery


class ReviewApiTests(unittest.TestCase):
    def test_review_is_read_only_and_reports_gaps(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            analysis = root / "ANALYSIS-CASE.md"
            analysis.write_text("# Analysis\n", encoding="utf-8")
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            report = review_delivery(
                artifacts={"ANALYSIS": analysis, "FEATURE": root / "FEATURE-CASE.md"},
                handoff_target="FEATURE",
                required=["ANALYSIS", "FEATURE"],
            )
            self.assertFalse(report["writes"])
            for key in ("scope", "conclusions", "evidence", "impact", "gaps", "suggestions"):
                self.assertIn(key, report)
            self.assertIn("FEATURE", report["gaps"])
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)
            self.assertEqual(analysis.read_text(encoding="utf-8"), "# Analysis\n")
