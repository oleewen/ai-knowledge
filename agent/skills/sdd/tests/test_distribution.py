from pathlib import Path
import unittest

from agent.modules.core.development.packaging import closure, load
from agent.modules.core.development.skills import check_skill

MODULE = Path(__file__).resolve().parents[1]
AGENT = MODULE.parents[1]
EXTERNAL_ONLY = ("implement", "tdd", "code-review", "implement-spec", "to-spec", "to-tickets")


class Distribution(unittest.TestCase):
    def test_evidence_package_is_distributed(self):
        from scripts.lib.evidence_core import requirements, stage, store

        included = load(MODULE)["distribution"]["include"]
        for module in requirements, stage, store:
            self.assertIn(Path(module.__file__).relative_to(MODULE).as_posix(), included)

    def test_coordinator_package(self):
        self.assertEqual(MODULE.name, "sdd")
        self.assertEqual(check_skill(MODULE), ("skill", "sdd"))
        self.assertIn("LICENSE", load(MODULE)["distribution"]["include"])
        self.assertTrue((MODULE / "LICENSE").is_file())
        for name in EXTERNAL_ONLY:
            self.assertFalse((AGENT / "skills" / name).exists(), name)

    def test_public_acceptance_interface(self):
        from scripts.lib import acceptance

        package = load(MODULE)
        path = package["exports"]["acceptance_api"]
        self.assertEqual((MODULE / path).resolve(), Path(acceptance.__file__).resolve())
        self.assertIn(path, package["distribution"]["include"])
        self.assertEqual(set(acceptance.__all__),
                         {"requirements_digest", "current_context", "acceptance_errors"})
        for name in acceptance.__all__:
            self.assertTrue(callable(getattr(acceptance, name)))
        commands = (MODULE / "references/commands.md").read_text()
        for private in ("scripts.lib.tickets", "inspect_feature(", "load_ticket("):
            self.assertNotIn(private, commands)

    def test_selected_skills_only_pull_direct_runtime_modules(self):
        module = load(MODULE)
        markdown = "core/foundation/common/markdown"
        self.assertEqual(set(module["dependencies"]), {markdown})
        catalog = [module, load(AGENT / "modules" / markdown)]
        roots = {("skill", "sdd")}
        self.assertEqual(set(closure(catalog, roots)), roots | {("module", markdown)})
