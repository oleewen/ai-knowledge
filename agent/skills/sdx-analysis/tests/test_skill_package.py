"""sdx-analysis package contract and thin Analysis orchestration."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "analysis.py"


class AnalysisPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-analysis"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("ANALYSIS", text)
        self.assertIn("不分配 FR", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.sdx", text)
        self.assertIn("validate", text)
        self.assertNotIn("validate-analysis.sh", text)
        self.assertNotIn("def validate(", text)

    def test_validate_does_not_write(self):
        with tempfile.TemporaryDirectory(prefix="sdx-analysis-") as tmp:
            target = Path(tmp) / "ANALYSIS-CASE.md"
            original = "# Analysis\n"
            target.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "validate", "--file", str(target)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertIn(result.returncode, (0, 1))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "sdx-analysis" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "sdx-feature" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
