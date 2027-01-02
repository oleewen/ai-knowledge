from pathlib import Path
import unittest

from agent.modules.core.development.packaging import closure, load
from agent.modules.core.development.skills import check_skill

MODULE = Path(__file__).resolve().parents[2]
AGENT = MODULE.parents[1]
EXTERNAL_ONLY = ("implement", "tdd", "code-review", "implement-spec", "to-spec", "to-tickets")


class Distribution(unittest.TestCase):
    def test_evidence_package_is_distributed(self):
        from scripts.lib.evidence_core import requirements, stage, store

        included = load(MODULE)["distribution"]["include"]
        for module in requirements, stage, store:
            self.assertIn(Path(module.__file__).relative_to(MODULE).as_posix(), included)

    def test_retro_modules_are_distributed(self):
        from scripts.lib import delivery_metrics, improvement, retention, timing

        included = load(MODULE)["distribution"]["include"]
        for module in delivery_metrics, improvement, retention, timing:
            self.assertIn(Path(module.__file__).resolve().relative_to(MODULE).as_posix(), included)

    def test_coordinator_package(self):
        self.assertEqual(MODULE.name, "sdd")
        self.assertEqual(check_skill(MODULE), ("skill", "sdd"))
        self.assertIn("LICENSE", load(MODULE)["distribution"]["include"])
        self.assertTrue((MODULE / "LICENSE").is_file())
        for name in EXTERNAL_ONLY:
            self.assertFalse((AGENT / "skills" / name).exists(), name)

    def test_only_unified_entrypoints(self):
        package = load(MODULE)
        self.assertFalse({"publish", "dispatch", "timing", "acceptance_api"} & package["exports"].keys())
        for name in ("publish", "dispatch"):
            self.assertFalse((MODULE / "scripts" / (name + ".py")).exists())
        self.assertNotIn("__main__", (MODULE / "scripts/lib/timing.py").read_text())
        self.assertIn(f"## 契约 {package['contract']}", (MODULE / "references/commands.md").read_text())

    def test_runtime_coverage(self):
        included = [MODULE / path for path in load(MODULE)["distribution"]["include"]]
        for folder, pattern in (("scripts", "*.py"), ("assets", "*"), ("references", "*.md")):
            for path in (MODULE / folder).rglob(pattern):
                if path.is_file():
                    self.assertTrue(any(path.is_relative_to(root) for root in included), path)
        for root in included:
            self.assertNotIn(root.relative_to(MODULE).parts[0], {"tests", "evals"})

    def test_public_acceptance_interface(self):
        from scripts import api

        package = load(MODULE)
        path = package["exports"]["api"]
        self.assertEqual((MODULE / path).resolve(), Path(api.__file__).resolve())
        self.assertIn(path, package["distribution"]["include"])
        self.assertEqual(set(api.__all__),
                         {"status", "WorkspaceError", "resolve_feature", "resolve_issue", "export_materials",
                          "requirements_digest", "current_context", "acceptance_errors"})
        for name in api.__all__:
            self.assertTrue(callable(getattr(api, name)))
        commands = (MODULE / "references/commands.md").read_text()
        for private in ("scripts.lib.tickets", "inspect_feature(", "load_ticket("):
            self.assertNotIn(private, commands)

    def test_selected_skills_only_pull_direct_runtime_modules(self):
        module = load(MODULE)
        common = "core/foundation/common/"
        direct = {common + name for name in ("markdown", "filesystem", "yaml", "git")}
        self.assertEqual(set(module["dependencies"]), direct)
        required = direct | {common + "runtime"}
        catalog = [module] + [load(AGENT / "modules" / name) for name in required]
        roots = {("skill", "sdd")}
        self.assertEqual(set(closure(catalog, roots)), roots | {("module", name) for name in required})
