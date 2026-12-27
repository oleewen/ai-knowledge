import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTING = Path(__file__).resolve().parents[1]
AGENT = TESTING.parents[1]


class CaseRunnerTests(unittest.TestCase):
    def test_parallel_failure_and_skip_preserve_exit_and_redact_subtest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            integration = root / "agent/dev/integration"
            integration.mkdir(parents=True)
            testing = integration.parent / "testing"
            testing.symlink_to(TESTING)
            (root / "agent/modules").symlink_to(AGENT / "modules")
            (integration / "test_skip.py").write_text("""
import unittest
class Example(unittest.TestCase):
    def test_skip(self):
        with self.subTest(value="private-example"):
            self.skipTest("unavailable")
""")
            (integration / "test_failure.py").write_text("""
import unittest
class Example(unittest.TestCase):
    def test_failure(self):
        self.fail("injected")
""")
            batch = root / "results"
            cmd = ["bash", testing / "run.sh", "--suite", "integration", "--jobs", "2"]
            env = {**os.environ, "TEST_PYTHON": sys.executable, "EXAMPLE_TOKEN": "private-example"}
            for extra in ([], ["--results-dir", batch]):
                run = subprocess.run(cmd + extra, capture_output=True, text=True, env=env)
                self.assertEqual(1, run.returncode, run.stderr)
                self.assertIn("injected", run.stdout)
            raw = (batch / "report.json").read_text()
            details = json.loads(raw)["results"][0]["details"]
            self.assertEqual(1, details["exit_code"])
            self.assertEqual([0, 1], sorted(r["exit_code"] for r in details["processes"]))
            self.assertEqual(2, len(details["collected"]))
            self.assertEqual(1, len(details["skipped"]))
            self.assertNotIn("private-example", raw)

    def test_engine_after_integration_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-c", """
import test_ontology_module_boundaries, knowledge_validation
import subprocess, sys
subprocess.run(sys.argv[1:], check=True)
""", "bash", TESTING / "run.sh", "--suite", "module:knowledge/ontology/engine:engine",
                            "--results-dir", Path(tmp) / "batch"], check=True,
                           env={**os.environ, "TEST_PYTHON": sys.executable,
                                "PYTHONPATH": os.pathsep.join(map(str, (
                                    AGENT, AGENT / "dev/integration",
                                    AGENT / "modules/knowledge/instance/cli/scripts")))})
            report = json.loads((Path(tmp) / "batch/report.json").read_text())
            details = report["results"][0]["details"]
            self.assertEqual(details["cases"], len(details["collected"]))
            self.assertTrue(any(t.endswith(".test_shacl_without_storage")
                                for t in details["collected"]))
            self.assertEqual(10, len(details["slowest"]))
            self.assertEqual([], details["skipped"])


if __name__ == "__main__":
    unittest.main()
