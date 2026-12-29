"""Exercise the published skill with only its declared runtime dependencies."""
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest

import yaml

AGENT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AGENT))

from modules.core.development.skills import check_skill
from modules.platform.distribution.installation import Install


class GrillingDistribution(unittest.TestCase):
    def test_isolated_install_and_references(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp).resolve() / "store"
            store.mkdir()
            install = Install(store, packages=("grilling",))
            plan = install.preview()
            self.assertCountEqual(
                [p["name"] for p in plan["lock"]["packages"]],
                ["grilling", "core/collaboration/interaction/grilling",
                 "core/collaboration/interaction/questioning"],
            )
            install.apply(plan["approval"], gate=lambda repo: "isolated")
            store = store / ".agents"
            skill = store / "skills/grilling"
            self.assertEqual(check_skill(skill, runtime=True), ("skill", "grilling"))
            entry = (skill / "SKILL.md").read_text()
            self.assertLessEqual(len(entry.splitlines()), 55)
            for name in ("gates.md", "workflow.md", "gotchas.md"):
                self.assertIn(f"](references/{name})", entry)
                self.assertTrue((skill / "references" / name).is_file())
            for folder in ("tests", "evals"):
                self.assertFalse((skill / folder).exists())
            ui = yaml.safe_load((skill / "agents/openai.yaml").read_text())
            self.assertIn("$grilling", ui["interface"]["default_prompt"])
            self.assertTrue(ui.get("policy", {}).get("allow_implicit_invocation", True))
            for doc in skill.rglob("*.md"):
                for href in re.findall(r"\]\(([^)#]+)", doc.read_text()):
                    if href.startswith("https://"):
                        continue
                    target = (doc.parent / href).resolve()
                    self.assertIn(store, target.parents, href)
                    self.assertTrue(target.is_file(), href)
