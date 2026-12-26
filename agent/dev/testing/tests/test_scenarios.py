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

    def test_release_includes_skill_combinations(self):
        self.assertIn("test_release_skills", listing("--suite", "release"))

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

    def test_strict_discovery_is_public_and_default_stays_tolerant(self):
        from pathlib import Path
        import subprocess
        import sys
        import tempfile
        root = Path(__file__).resolve().parents[4]
        import os
        discovery = root / "agent/dev/testing/discovery.py"
        run_sh = root / "agent/dev/testing/run.sh"
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "agent/skills/odd/tests"
            pkg.mkdir(parents=True)
            (pkg.parent / "manifest.yaml").write_text("kind: skill\nname: odd\n")
            (pkg / "odd.rb").write_text("exit")
            plain = subprocess.run([sys.executable, "-B", str(discovery), tmp],
                                   capture_output=True, text=True)
            self.assertEqual(plain.returncode, 0, plain.stderr)
            self.assertIn("warning", plain.stderr)
            strict = subprocess.run([sys.executable, "-B", str(discovery), tmp, "--strict"],
                                    capture_output=True, text=True)
            self.assertNotEqual(strict.returncode, 0)
            self.assertIn(str(pkg), strict.stderr)
            result = subprocess.run([sys.executable, "-B", str(discovery), tmp,
                                     "--strict", "--suite", "skill:odd:odd"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(str(pkg), result.stderr)
            env = {**os.environ, "PYTHON": sys.executable, "TEST_PYTHON": sys.executable,
                   "KNOWLEDGE_PYTHON": sys.executable, "BASH5": "/opt/homebrew/bin/bash"}
            strict_run = subprocess.run([sys.executable, "-B", str(root / "agent/dev/testing/runner.py"),
                                         "quick", "", "--strict", "--root", tmp, "--"],
                                        capture_output=True, text=True, cwd=tmp, env=env)
            self.assertNotEqual(strict_run.returncode, 0)
            self.assertIn(str(pkg), strict_run.stderr)
            plain_run = subprocess.run([sys.executable, "-B", str(root / "agent/dev/testing/runner.py"),
                                        "quick", "", "--root", tmp, "--"],
                                       capture_output=True, text=True, cwd=tmp, env=env)
            self.assertEqual(plain_run.returncode, 0, plain_run.stderr)
            self.assertIn("warning", plain_run.stderr)
