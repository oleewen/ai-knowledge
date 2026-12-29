"""增量任务 4：隔离安装树内所有 v2 消费者同批验收。"""
from __future__ import annotations

import hashlib
import os
import subprocess
import json
import sys
import tempfile
import unittest
from pathlib import Path
from support import isolated_install

ROOT = Path(__file__).resolve().parents[3]
MODEL = ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
TEMPLATE = ROOT / "agent/modules/knowledge/ontology/model/templates/schema-template.json"
GENERATED = ROOT / "agent/modules/knowledge/ontology/model/generated/profile.schema.json"

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


PROBE = """
import importlib
import sys
from pathlib import Path

store = Path.cwd()
sys.path.insert(0, str(store))
name = sys.argv[1]
api = importlib.import_module(name)
assert Path(api.__file__).resolve().is_relative_to(store)
schema = store / "modules/knowledge/ontology/model/schemas/schema.json"
if name.endswith("identity"):
    assert api.identity("MS-order", "APP-a") == "APP-a/MS-order"
    assert api.MODEL_PATH.resolve() == schema
else:
    assert api.SCHEMA_PATH.resolve() == schema
    if not name.endswith("cli.main"):
        assert api._schema()["version"] == "2.0.0"
for key, module in sys.modules.items():
    if key.startswith("modules.") and getattr(module, "__file__", None):
        assert Path(module.__file__).resolve().is_relative_to(store), key
"""
CONSUMERS = (
    "modules.knowledge.instance.cli.scripts.knowledge_validation.rules_loader",
    "modules.knowledge.instance.cli.scripts.knowledge_validation.ontology_profile",
    "modules.knowledge.ontology.engine.cli.main",
)


class Task4V2ConsumerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task4-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.store = self.home / ".agents"
        self.home.mkdir()
        result = isolated_install(ROOT, self.home, "knowledge/instance/cli,knowledge/instance/identity,knowledge/ontology/engine")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.store / "dev").exists())

    def test_all_consumers_resolve_same_v2_model_and_record_paths(self):
        v2_sha = sha(MODEL)
        self.assertEqual(json.loads(MODEL.read_text())["version"], "2.0.0")
        records = {
            "model": {"path": str(self.store / "modules/knowledge/ontology/model/schemas/schema.json"), "version": "2.0.0", "sha256": v2_sha},
            "template": {"path": str(self.store / "modules/knowledge/ontology/model/templates/schema-template.json"), "version": "2.0.0", "sha256": sha(TEMPLATE)},
            "profile": {"path": str(self.store / "modules/knowledge/ontology/model/generated/profile.schema.json"), "sha256": sha(GENERATED)},
        }
        for item in records.values():
            self.assertTrue(Path(item["path"]).is_file())
            self.assertEqual(sha(Path(item["path"])), item["sha256"])
        self.assertEqual(len({items["sha256"] for items in records.values()}), 3)

    def probe(self, name):
        return subprocess.run([sys.executable, "-IB", "-c", PROBE, name], cwd=self.store,
                              env=dict(HOME=str(self.home), PATH=os.environ["PATH"]),
                              capture_output=True, text=True)

    def test_rules_identity_profile_engine_and_seed_use_v2_when_available(self):
        for name in (*CONSUMERS, "modules.knowledge.instance.identity"):
            with self.subTest(name=name):
                result = self.probe(name)
                self.assertEqual(result.returncode, 0, result.stderr)
        template = self.store / "modules/knowledge/ontology/model/templates/schema-template.json"
        self.assertEqual(sha(template), sha(TEMPLATE))
        self.assertIn("{{META_SCHEMA_SHA256}}", template.read_text())

    def test_missing_v2_resource_fails_closed_without_v1_fallback(self):
        v2 = self.store / "modules/knowledge/ontology/model/schemas/schema.json"
        v2.rename(self.root / "withheld.json")
        for name in CONSUMERS:
            with self.subTest(name=name):
                result = self.probe(name)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("RuntimeError:", result.stderr)
                self.assertIn(str(v2.resolve()), result.stderr)

    def test_install_plan_and_manifest_point_to_same_v2_model(self):
        manifest = self.store / "modules/knowledge/ontology/model/manifest.yaml"
        self.assertIn("knowledge/ontology/model", manifest.read_text())
        from modules.platform.distribution.installation import Install
        plan = Install(self.root, packages=("knowledge/ontology/model",)).preview()
        self.assertEqual(plan["lock"]["packages"][0]["manifest_sha256"], sha(manifest))


if __name__ == "__main__":
    unittest.main()
