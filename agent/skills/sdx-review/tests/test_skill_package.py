"""sdx-review package: read-only cross-stage trace and readiness."""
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


class ReviewPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-review"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("只读", text)
        self.assertIn("不修改正文", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("review_delivery", text)
        self.assertNotIn("def review_delivery", text)
        self.assertNotIn("apply", text.split("choices")[1][:80] if "choices" in text else text)

    def test_review_does_not_write_or_approve(self):
        with tempfile.TemporaryDirectory(prefix="sdx-review-") as tmp:
            root = Path(tmp)
            analysis = root / "ANALYSIS-CASE.md"
            original = "# Analysis\n"
            analysis.write_text(original, encoding="utf-8")
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--handoff-target", "FEATURE",
                 "--artifact", f"ANALYSIS={analysis}",
                 "--artifact", f"FEATURE={root / 'FEATURE-CASE.md'}",
                 "--required", "ANALYSIS,FEATURE"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            for key in ("scope", "conclusions", "evidence", "impact", "gaps", "suggestions"):
                self.assertIn(key, report)
            self.assertIn("FEATURE", report["gaps"])
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)

    def test_review_has_no_apply_action(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "apply", "--handoff-target", "FEATURE"],
            check=False, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        expects = {item["expect"] for item in samples["samples"]}
        self.assertIn("sdx-review", expects)
        self.assertIn("doc-review", expects)
        self.assertIn("kn-review", expects)


if __name__ == "__main__":
    unittest.main()
