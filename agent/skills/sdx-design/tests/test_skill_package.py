"""sdx-design package: consume specs independently and block missing FUNCTION."""
from __future__ import annotations

from hashlib import sha256
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "design.py"


class DesignPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-design"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("只读消费", text)
        self.assertIn("缺必要规约", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("consume_specs", text)
        self.assertIn("validate", text)
        self.assertNotIn("validate-dsd.sh", text)
        self.assertNotIn("def consume_specs", text)
        self.assertNotIn("sdx-function-spec", text)

    def test_missing_function_blocks_formal_design(self):
        with tempfile.TemporaryDirectory(prefix="sdx-design-") as tmp:
            root = Path(tmp)
            asd = root / "ASD-CASE-1.md"
            asd.write_text(
                "---\nid: ASD-CASE-1\nparent: PRD-CASE-1\nversion: 1.0.0\nstatus: approved\n---\n"
                "### 3.1 需求规约摘要\n"
                "| 应用 | 规约文件 | 规约描述 |\n"
                "| --- | --- | --- |\n"
                "| APP-API | FUNCTION-CASE-1-api.md | 账户能力 |\n",
                encoding="utf-8",
            )
            dsd = root / "DSD-CASE-1.md"
            original = "---\nid: DSD-CASE-1\nparent: FUNCTION-CASE-1-api\nversion: 1.0.0\nstatus: draft\n---\n"
            dsd.write_text(original, encoding="utf-8")
            sys.path.insert(0, str(AGENT))
            from modules.sdx.architecture.handoff import allocation_digest, read_artifact

            allocation, _ = allocation_digest(read_artifact(asd, "ASD"))
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps({
                "schema_version": 1,
                "allocation_sha256": allocation,
                "asd": {
                    "path": asd.name, "id": asd.stem, "version": "1.0.0",
                    "sha256": sha256(asd.read_bytes()).hexdigest(),
                },
                "functions": [],
                "designs": [],
            }), encoding="utf-8")
            blocked = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "consume",
                 "--file", str(dsd), "--baseline", str(baseline)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("FUNCTION", blocked.stderr)
            self.assertEqual(dsd.read_text(encoding="utf-8"), original)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        expects = {item["expect"] for item in samples["samples"]}
        self.assertIn("sdx-design", expects)
        self.assertIn("sdx-architecture", expects)
        self.assertIn("sdx-function-spec", expects)


if __name__ == "__main__":
    unittest.main()
