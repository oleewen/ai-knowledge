"""Public Shared read-only delivery review API."""
from __future__ import annotations

from hashlib import sha256
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.sdx.shared import review_delivery  # noqa: E402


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

    def test_review_reports_baseline_drift_and_missing_baseline(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            analysis = root / "ANALYSIS-CASE.md"
            original = b"# Analysis\n"
            analysis.write_bytes(original)
            missing = review_delivery(
                artifacts={"ANALYSIS": analysis},
                handoff_target="FEATURE",
                required=["ANALYSIS"],
            )
            self.assertFalse(missing["writes"])
            self.assertIn("baseline", missing.get("incomplete", []))
            self.assertNotEqual(missing["conclusions"], ["ready"])
            digest = sha256(original).hexdigest()
            matching = review_delivery(
                artifacts={"ANALYSIS": analysis},
                handoff_target="FEATURE",
                required=["ANALYSIS"],
                baseline={"ANALYSIS": digest},
            )
            self.assertEqual(matching.get("drift", []), [])
            self.assertNotIn("baseline", matching.get("incomplete", []))
            analysis.write_bytes(b"# Analysis changed\n")
            drifted = review_delivery(
                artifacts={"ANALYSIS": analysis},
                handoff_target="FEATURE",
                required=["ANALYSIS"],
                baseline={"ANALYSIS": digest},
            )
            self.assertIn("ANALYSIS", drifted.get("drift", []))
            self.assertNotEqual(drifted["conclusions"], ["ready"])
            self.assertFalse(drifted["writes"])
            self.assertEqual(analysis.read_bytes(), b"# Analysis changed\n")
