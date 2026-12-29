"""M0 迁移验收环境的合成包和故障注入。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

DEV = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(DEV / "testing"), str(DEV / "tooling")]
import migration_harness as harness
from architecture import audit_graph


class MigrationHarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "repo"
        self.root.mkdir()
        self.a = self.package("a")
        self.b = self.package("b")

    def package(self, name, /, **overrides):
        package = self.root / "modules" / name
        package.mkdir(parents=True, exist_ok=True)
        manifest = dict(kind="module", name=name, schema=2, version="2026.1219.1",
                        contract="1.0.0", exports={"data": "data.txt"},
                        distribution={"include": ["data.txt"]})
        manifest.update(overrides)
        (package / "manifest.yaml").write_text(yaml.safe_dump(manifest))
        (package / "data.txt").write_text(name)
        return package

    def test_valid_and_missing_manifest(self):
        self.assertEqual(harness.check_packages(self.root, [self.a, self.b]), [])
        absent = self.root / "modules" / "absent"
        self.assertEqual(harness.check_packages(self.root, [absent]),
                         ["missing: modules/absent/manifest.yaml"])

    def test_duplicate(self):
        self.package("b", **{"name": "a"})
        self.assertIn("ARCH-10", {hit["rule"] for hit in audit_graph(self.root)})

    def test_cycle(self):
        self.package("a", dependencies={"b": "[1.0.0, 2.0.0)"})
        self.package("b", dependencies={"a": "[1.0.0, 2.0.0)"})
        self.assertEqual([hit["rule"] for hit in audit_graph(self.root)], ["ARCH-04"] * 2)

    def test_reverse_dev_reference(self):
        (self.a / "run.py").write_text("import sys  # dev/tooling/architecture.py\n")
        hits = audit_graph(self.root)
        self.assertIn(("ARCH-03", "modules/a/run.py"), {(h["rule"], h["source"]) for h in hits})

    def test_resource_ownership(self):
        (self.a / "alias").symlink_to(self.b, target_is_directory=True)
        for path in ("tests/log", "evals/result", "reports/session", ".env"):
            item = self.a / path
            item.parent.mkdir(exist_ok=True)
            item.write_text("fixture")
        for path in ("reports/session", ".env", "../b/data.txt", "alias", "alias/data.txt", "tests/log", "evals/result"):
            with self.subTest(path=path):
                self.package("a", distribution={"include": [path]})
                findings = harness.check_packages(self.root, [self.a])
                self.assertIn("resource: modules/a/" + path, findings)

    def test_isolation_and_timeout(self):
        log = self.base / "environment"
        probe = ("import os,pathlib; print(os.environ['HOME']); "
                 "assert not list(pathlib.Path(os.environ['INSTALL_ROOT']).iterdir())")
        self.assertEqual(harness.isolated([sys.executable, "-c", probe], self.root, log, 5), 0)
        home = Path(log.read_text().strip())
        self.assertNotEqual(home, Path.home())
        self.assertFalse(home.exists())
        code = harness.isolated([sys.executable, "-c", "import time; time.sleep(30)"],
                                self.root, self.base / "slow", 0.2)
        self.assertEqual(code, 124)

    def test_resume_missing_only_and_reject_drift(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        first = self.base / "first"
        names = ["passed", "broken", "missing"]
        calls = []

        def fake(command, cwd, log, timeout):
            name = command[-1]
            calls.append(name)
            if len(calls) == 3:
                raise InterruptedError()
            log.write_text("Ran 1 test\n")
            return int(name == "broken")

        with patch.object(harness, "isolated", fake):
            with self.assertRaises(ValueError):
                harness.run_round(self.root, [], first, 5)
            with self.assertRaises(InterruptedError):
                harness.run_round(self.root, names, first, 5)
            result = harness.run_round(self.root, names, self.base / "resume", 5, first)
            self.assertEqual(calls, names + ["missing"])
            self.assertEqual(result["codes"], {"passed": 0, "broken": 1, "missing": 0})
            self.assertEqual(result["before"], result["after"])
            (self.a / "data.txt").write_text("changed")
            with self.assertRaises(ValueError):
                harness.run_round(self.root, names, self.base / "stale", 5, first)

    def test_detect_writes_and_restore(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        item = self.a / "data.txt"
        original = item.read_bytes()
        before = harness.snapshot(self.root)
        item.write_text("mutation")
        self.assertNotEqual(harness.snapshot(self.root), before)
        item.write_bytes(original)
        self.assertEqual(harness.snapshot(self.root), before)

    def test_zero_cases_are_not_success(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        def empty(command, cwd, log, timeout):
            log.write_text("Ran 0 tests in 0.000s\nOK\n")
            return 0
        with patch.object(harness, "isolated", empty):
            result = harness.run_round(self.root, ["empty"], self.base / "out", 5)
        self.assertEqual(result["codes"]["empty"], 2)
