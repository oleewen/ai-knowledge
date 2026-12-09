"""Regression tests for loading validation rules from an installed Agent tree."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / "agent/scripts/tools/knowledge_validation/rules_loader.py"
SCHEMA_PATHS = (
    "agent/semantics/governance/glossary.md",
    "agent/semantics/schema/relations.md",
    "agent/semantics/governance/governance.md",
    "agent/semantics/schema/perspective-meta.md",
)


class InstalledRulesLoaderTests(unittest.TestCase):
    def test_installed_layout_resolves_agent_semantics(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rules-loader-installed-") as tmp:
            agent = Path(tmp) / ".agents"
            target = agent / "scripts/tools/knowledge_validation/rules_loader.py"
            target.parent.mkdir(parents=True)
            shutil.copy2(SOURCE, target)
            for rel in SCHEMA_PATHS:
                source = ROOT / rel
                dest = agent / rel.removeprefix("agent/")
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)

            spec = importlib.util.spec_from_file_location("installed_rules_loader", target)
            self.assertIsNotNone(spec)
            self.assertIsNotNone(spec.loader)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            self.assertTrue(all(path.is_file() for path in module.SCHEMA_FILES.values()))
            self.assertIn("parent", module.load_inverse())


if __name__ == "__main__":
    unittest.main()
