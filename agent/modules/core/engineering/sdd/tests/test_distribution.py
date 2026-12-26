from pathlib import Path
import unittest

from agent.modules.core.development.packaging import closure, load
from agent.modules.core.development.skills import check_skill

MODULE = Path(__file__).resolve().parents[1]
AGENT = MODULE.parents[3]
DIRECT = ("implement", "tdd", "code-review")
ORCHESTRATED = DIRECT + ("implement-spec",)
FULL = ORCHESTRATED + ("to-spec", "to-tickets", "grilling")
SDD_USERS = {"implement", "implement-spec", "to-spec", "to-tickets"}


class Distribution(unittest.TestCase):
    def test_independent_packages_include_upstream_license(self):
        license_bytes = (AGENT / "dev/sdd-upstream/LICENSE").read_bytes()
        for name in FULL:
            with self.subTest(skill=name):
                root = AGENT / "skills" / name
                self.assertEqual(check_skill(root), ("skill", name))
                self.assertIn("LICENSE", load(root)["distribution"]["include"])
                self.assertEqual((root / "LICENSE").read_bytes(), license_bytes)

    def test_selected_skills_only_pull_direct_runtime_modules(self):
        module = load(MODULE)
        catalog = [module]
        for name in FULL:
            skill = load(AGENT / "skills" / name)
            expected = {"core/engineering/sdd"} if name in SDD_USERS else set()
            self.assertEqual(set(skill["dependencies"]), expected, name)
            catalog.append(skill)
        for group in [*((name,) for name in FULL), DIRECT, ORCHESTRATED, FULL]:
            with self.subTest(group=group):
                roots = {("skill", name) for name in group}
                expected = roots.copy()
                if SDD_USERS.intersection(group):
                    expected.add(("module", "core/engineering/sdd"))
                self.assertEqual(set(closure(catalog, roots)), expected)
