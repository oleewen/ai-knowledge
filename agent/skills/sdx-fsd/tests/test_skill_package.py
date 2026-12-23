"""sdx-fsd package: independent FSD writing over Architecture."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "fsd.py"


class FunctionSpecPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-fsd"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("FSD", text)
        self.assertIn("不复制架构模板", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("validate_fsd", text)
        self.assertNotIn("sdx-architect", text)
        self.assertNotIn("def validate_fsd", text)
        self.assertNotIn("asd-template", text)

    def test_validate_is_read_only(self):
        with tempfile.TemporaryDirectory(prefix="sdx-function-") as tmp:
            target = Path(tmp) / "FSD-CASE-1-api.md"
            original = "---\nid: FSD-CASE-1-api\nparent: ASD-CASE-1\nversion: 1.0.0\nstatus: draft\n---\n"
            target.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "validate", "--file", str(target)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertIn(result.returncode, (0, 1))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        expects = {item["expect"] for item in samples["samples"]}
        self.assertIn("sdx-fsd", expects)
        self.assertIn("sdx-architecture", expects)
        self.assertIn("sdx-design", expects)


if __name__ == "__main__":
    unittest.main()
