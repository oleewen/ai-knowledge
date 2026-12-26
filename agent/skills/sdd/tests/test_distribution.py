from pathlib import Path
import unittest

from agent.modules.core.development.packaging import closure, load
from agent.modules.core.development.skills import check_skill

MODULE = Path(__file__).resolve().parents[1]
AGENT = MODULE.parents[1]
EXTERNAL = ("implement", "tdd", "code-review", "implement-spec", "to-spec", "to-tickets", "grilling")



class Distribution(unittest.TestCase):
    def test_only_coordinator_is_packaged(self):
        self.assertEqual(MODULE.name, "sdd")
        self.assertEqual(check_skill(MODULE), ("skill", "sdd"))
        self.assertIn("LICENSE", load(MODULE)["distribution"]["include"])
        self.assertTrue((MODULE / "LICENSE").is_file())
        for name in EXTERNAL:
            self.assertFalse((AGENT / "skills" / name).exists(), name)

    def test_selected_skills_only_pull_direct_runtime_modules(self):
        module = load(MODULE)
        markdown = "core/foundation/common/markdown"
        self.assertEqual(set(module["dependencies"]), {markdown})
        catalog = [module, load(AGENT / "modules" / markdown)]
        roots = {("skill", "sdd")}
        self.assertEqual(set(closure(catalog, roots)), roots | {("module", markdown)})
