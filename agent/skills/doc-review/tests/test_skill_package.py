"""doc-review package contract: read-only expression review, no auto-revise."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "review.py"


class DocReviewPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "doc-review"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("只读", text)
        self.assertIn("不自动修订", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("review_expression", text)
        self.assertNotIn("docs-revise", text)
        self.assertNotIn("apply_simplify", text)
        self.assertNotIn("def review_expression", text)

    def test_review_does_not_write_or_revise(self):
        with tempfile.TemporaryDirectory(prefix="doc-review-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            original = "Body without heading.\n\nSee [missing](no-such.md).\n"
            target.write_text(original, encoding="utf-8")
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--target", str(target), "--category", "A"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            for key in ("scope", "issues", "evidence", "severity", "impact",
                        "suggestions", "unverified", "machine", "semantic"):
                self.assertIn(key, report)
            self.assertTrue(report["issues"])
            unverified = " ".join(str(item) for item in report["unverified"])
            for item in ("audience", "consistency", "contracts"):
                self.assertIn(item, unverified)
            audience = str((report.get("semantic") or {}).get("audience") or "")
            self.assertNotIn("未见可判定表达违例", audience)
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_validate_reports_machine_results_separately(self):
        with tempfile.TemporaryDirectory(prefix="doc-review-validate-") as tmp:
            target = Path(tmp) / "guide.md"
            original = "Body without heading.\n"
            target.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--target", str(target), "--category", "A", "--validate"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            self.assertIn("validation", report["machine"])
            self.assertIn("semantic", report)
            checks = {item.get("check") for item in report["machine"]["validation"]}
            self.assertTrue({"title", "references"} <= checks or {"expression", "references"} <= checks)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_review_has_no_apply_action(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "apply", "--target", "guide.md"],
            check=False, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "doc-review" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-review" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
