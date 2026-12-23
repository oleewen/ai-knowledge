"""sdx-test package: test design only, no execution or release permission."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "testing.py"


class TestPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-test"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("不执行测试", text)
        self.assertIn("盲区", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("coverage_scope", text)
        self.assertIn("validate", text)
        self.assertNotIn("validate-test.sh", text)
        self.assertNotIn("def coverage_scope", text)

    def test_missing_design_lists_blind_spots(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "coverage",
             "--prd", "--asd", "--function"],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["layers"], ["requirement"])
        self.assertTrue(report["blind_spots"])
        self.assertEqual(report["execution"], "not-run")
        self.assertFalse(report["release_permission"])
        self.assertFalse(report["writes"])

    def test_validate_does_not_write(self):
        with tempfile.TemporaryDirectory(prefix="sdx-test-") as tmp:
            target = Path(tmp) / "TDS-CASE.md"
            original = "# TDS\n"
            target.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "validate", "--file", str(target)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertIn(result.returncode, (0, 1))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "sdx-test" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "sdx-design" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
