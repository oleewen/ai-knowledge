"""agent-publish package contract and local combination publishing."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "publish.py"


class AgentPublishPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-publish"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("本地", text)
        self.assertIn("知识库", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertIn("publishing", text)
        self.assertNotIn("def release_plan", text)

    def test_local_plan_releases_only_changed_packages(self):
        with tempfile.TemporaryDirectory(prefix="agent-publish-") as tmp:
            record = Path(tmp) / "record.json"
            output = Path(tmp) / "out"
            record.write_text(json.dumps({
                "previous": {"packages": {"demo": {"version": "2026.12.19.1", "digest": "a" * 64}}},
                "packages": {
                    "roots": ["demo"],
                    "manifests": [{
                        "kind": "skill",
                        "name": "demo",
                        "version": "2026.12.19.1",
                        "digest": "a" * 64,
                        "dependencies": {},
                    }],
                },
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "plan", "--record", str(record), "--output", str(output)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["releases"], [])
            self.assertEqual(payload["combination"], ["demo"])
            self.assertTrue((output / "plan.json").is_file())
            self.assertFalse((output / "pushed").exists())

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "agent-publish" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] != "agent-publish" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
