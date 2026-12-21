import subprocess
import unittest
from pathlib import Path

TESTING = Path(__file__).resolve().parents[1]


def listing(*args, standalone=False):
    entry = TESTING / ("integration/run.sh" if standalone else "run.sh")
    return subprocess.check_output(["bash", entry, "--list", *args], text=True).splitlines()


class ScenarioTests(unittest.TestCase):
    def test_same_integration_selection(self):
        selected = listing("--suite", "integration")
        self.assertIn("test_ontology_generated", selected)
        self.assertEqual(selected, listing(standalone=True))

    def test_repository_constraints_remain_selectable(self):
        self.assertIn("test_collaboration_contracts", listing("--suite", "repository"))
        self.assertIn("test_task2_install_plan", listing("--suite", "install"))
        self.assertIn("test_compatibility", listing("--suite", "compatibility"))

    def test_responsibilities_cover_numbered_regressions(self):
        legacy = set(listing("--suite", "cutover"))
        self.assertEqual(legacy, {f"test_cutover_{n:02}" for n in range(1, 12)})
        legacy.update(name for name in listing(standalone=True) if name.startswith("test_task"))
        for role in ("design-pin", "dependencies", "path-safety", "digest", "generation",
                     "recovery", "entities", "identity", "checkers", "distribution",
                     "upgrade", "authoring", "install", "consumers", "validation", "publish"):
            legacy.difference_update(listing("--suite", role))
        self.assertFalse(legacy)
