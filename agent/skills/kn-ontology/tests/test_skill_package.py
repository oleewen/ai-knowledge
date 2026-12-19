"""docs-ontology package contract: capability subsets, query gap, no reverse write."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "ontology.py"


class KnOntologyPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-ontology"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("查询发现索引缺失", text)
        self.assertIn("不得自行转为构建", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("cli.main", text)
        self.assertIn("required_capabilities", text)
        self.assertIn("query_index_gap", text)
        self.assertNotIn("docs-ontology", text)
        self.assertNotIn("knowledge_ontology.py", text)
        self.assertNotIn("def build_database", text)

    def test_query_missing_index_does_not_build(self):
        with tempfile.TemporaryDirectory(prefix="kn-ontology-") as tmp:
            db = Path(tmp) / "missing.sqlite3"
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "search", "支付", "--db-path", str(db)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            payload = json.loads(result.stdout or result.stderr)
            self.assertEqual(payload["status"], "NOT_FOUND")
            self.assertFalse(payload["started_build"])
            self.assertFalse(db.exists())

    def test_validate_does_not_grant_persist(self):
        with tempfile.TemporaryDirectory(prefix="kn-ontology-validate-") as tmp:
            root = Path(tmp)
            knowledge = root / "knowledge"
            knowledge.mkdir()
            target = knowledge / "fact.md"
            original = "# Fact\n\nbody\n"
            target.write_text(original, encoding="utf-8")
            db = root / ".knowledge-index" / "knowledge.sqlite3"
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "validate", "--docs-dir", str(root), "--json"],
                check=False, capture_output=True, text=True,
            )
            self.assertFalse(db.exists())
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertFalse((root / ".knowledge-index").exists())
            payload = json.loads(result.stdout)
            self.assertEqual(payload.get("command"), "validate")
            self.assertIn("status", payload)
            self.assertFalse(payload.get("persist", False))
            self.assertNotIn("build_id", json.dumps(payload))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-ontology" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-index" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
