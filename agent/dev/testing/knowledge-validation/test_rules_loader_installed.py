"""Regression tests for loading validation rules from an installed Agent tree."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "agent/dev/tooling/tools/knowledge_validation/rules_loader.py"
SHIM = ROOT / "agent/dev/tooling/tools/knowledge_validation/model_loader.py"
SCHEMA_PATH = "agent/dev/migrations/ontology-v1/fixtures/schema.json"


class InstalledRulesLoaderTests(unittest.TestCase):
    def test_installed_layout_resolves_agent_semantics(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rules-loader-installed-") as tmp:
            agent = Path(tmp) / ".agents"
            target = agent / "scripts/tools/knowledge_validation/rules_loader.py"
            target.parent.mkdir(parents=True)
            shutil.copy2(SOURCE, target)
            shutil.copy2(SHIM, target.with_name("model_loader.py"))
            self.assertFalse((agent / "modules/knowledge/ontology/model/src/loader.py").exists())
            source = ROOT / SCHEMA_PATH
            dest = agent / SCHEMA_PATH.removeprefix("agent/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)

            spec = importlib.util.spec_from_file_location("installed_rules_loader", target)
            self.assertIsNotNone(spec)
            self.assertIsNotNone(spec.loader)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            self.assertTrue(module.SCHEMA_PATH.is_file())
            self.assertIn("parent", module.load_inverse())
            self.assertEqual(module.normalize_kind("BSD-L3"), "BSD3")
            self.assertEqual(module.load_scope_to_bsd_kind()["system"], "BSD3")


if __name__ == "__main__":
    unittest.main()
