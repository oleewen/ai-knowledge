"""Regression tests for loading validation rules from an installed Agent tree."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "agent/modules/knowledge/instance/cli/scripts/knowledge_validation/rules_loader.py"
SHIM = ROOT / "agent/modules/knowledge/instance/cli/scripts/knowledge_validation/model_loader.py"
SCHEMA_PATH = "agent/modules/knowledge/ontology/model/schemas/schema.json"


class InstalledRulesLoaderTests(unittest.TestCase):
    def test_installed_layout_resolves_agent_semantics(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rules-loader-installed-") as tmp:
            agent = Path(tmp) / ".agents"
            target = agent / "scripts/tools/knowledge_validation/rules_loader.py"
            target.parent.mkdir(parents=True)
            shutil.copy2(SOURCE, target)
            shutil.copy2(SHIM, target.with_name("model_loader.py"))
            if not (agent / "modules/knowledge/ontology/model/src/loader.py").is_file():
                canonical = ROOT / "agent/modules/knowledge/ontology/model/src/loader.py"
                dest_loader = agent / "modules/knowledge/ontology/model/src/loader.py"
                dest_loader.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(canonical, dest_loader)
            source = ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
            dest = agent / "modules/knowledge/ontology/model/schemas/schema.json"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            canonical = ROOT / "agent/modules/knowledge/ontology/model/src/loader.py"
            loader_dest = agent / "modules/knowledge/ontology/model/src/loader.py"
            loader_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(canonical, loader_dest)

            spec = importlib.util.spec_from_file_location("installed_rules_loader", target)
            self.assertIsNotNone(spec)
            self.assertIsNotNone(spec.loader)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            self.assertTrue(module.SCHEMA_PATH.is_file())
            self.assertEqual(module.SCHEMA_PATH.resolve(), (agent / "modules/knowledge/ontology/model/schemas/schema.json").resolve())
            self.assertEqual(module._schema()["version"], "2.0.0")
            self.assertIn("parent", module.load_inverse())
            self.assertEqual(module.normalize_kind("BSD-L2"), "BSD2")
            self.assertEqual(module.load_scope_to_bsd_kind(), {"enterprise": "BSD1"})
            self.assertEqual(module.load_bsd_levels(), [
                {"level": 1, "layer": "enterprise"},
                {"level": 2, "layer": "enterprise"},
                {"level": 3, "layer": "enterprise"},
            ])


if __name__ == "__main__":
    unittest.main()
