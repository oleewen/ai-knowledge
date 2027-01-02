"""Public CLI regression samples for local impact selection."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]


class Impact(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skills = self.root / "agent/skills"
        for name, dep in (("demo", ""), ("reader", "demo"), ("leaf", "reader"), ("install", "")):
            package = self.skills / name
            cases = package / "tests/cases"
            cases.mkdir(parents=True)
            (package / "manifest.yaml").write_text(
                f"kind: skill\nname: {name}\n" + (f"dependencies: {{{dep}: '*'}}\n" if dep else ""))
            (cases / "check.sh").write_text("true\n")
        self.config = self.skills / "install/tests/suites.yaml"
        self.config.write_text("""suites:
  - id: install
    runner: cases
    path: cases
    affected:
      - paths: [agent/skills/demo/**]
        cases: [check.sh]
""")
        self.title = self.skills / "demo/title.md"
        self.title.write_text("# Original\n")
        self.git("init", "-q")
        self.commit()
        self.title.write_text("# Changed\n")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                        *args], cwd=self.root, check=True)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def plan(self, *args):
        return subprocess.run([sys.executable, HERE / "affected.py", "--root", self.root, *args],
                              capture_output=True, text=True,
                              env={**os.environ, "AFFECTED_LOCAL_GATE": "1"})

    def test_candidate_unions_owner_transitive_and_implicit_suites(self):
        result = self.plan("--candidate")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ("demo", "reader", "leaf", "install"):
            self.assertIn(f"skill:{name}:{name}", result.stdout)
        self.assertIn("integration=1", result.stdout)

    def test_bad_mapping_blocks_even_when_config_change_requires_full(self):
        valid = self.config.read_text()
        for old, new in (("check.sh", "gone.sh"), ("check.sh", "../check.sh"),
                         ("demo/**", "unknown/**"), ("demo/**", "../demo/**"),
                         ("paths:", "path:"), ("[check.sh]", "[]")):
            with self.subTest(new=new):
                self.config.write_text(valid.replace(old, new))
                result = self.plan("--candidate")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("suites.yaml", result.stderr)
                self.assertIn("affected", result.stderr)

    def test_rule_change_and_public_interface_widen_to_full(self):
        for file in (self.config, self.skills / "demo/manifest.yaml"):
            with file.open("a") as stream:
                stream.write("# changed\n")
            self.assertIn("mode=full", self.plan("--candidate").stdout)
            self.commit()

    def test_candidate_rejects_r01_missing_test_directory_and_dependency(self):
        manifest = self.skills / "lost/manifest.yaml"
        manifest.parent.mkdir()
        for declaration, detail in (("distribution: {dev: [tests]}", "tests"),
                                    ("dependencies: {missing: '*'}", "missing")):
            manifest.write_text("kind: skill\nname: lost\n" + declaration + "\n")
            self.commit()
            self.title.write_text("# " + detail)
            result = self.plan("--candidate")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(detail, result.stderr)

    def test_same_round_full_failure_outside_selection_restores_full(self):
        report = self.root / ".git/full.json"
        report.write_text('{"baseline":"b","round_id":"r","complete":true,'
                          '"results":[{"identity":"integration","status":"FAIL"}]}')
        env = dict(os.environ, TEST_BASELINE="b", TEST_ROUND_ID="r",
                   AFFECTED_FULL_REPORT=str(report))
        result = subprocess.run([sys.executable, HERE / "affected.py", "--root", self.root,
                                 "--candidate"], capture_output=True, text=True, env=env)
        self.assertIn("mode=full", result.stdout)
        self.assertIn("integration", result.stderr)
