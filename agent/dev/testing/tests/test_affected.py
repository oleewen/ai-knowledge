import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTING = Path(__file__).resolve().parents[1]


class AffectedConsumers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        dev = self.root / "agent/dev"
        dev.mkdir(parents=True)
        testing = dev / "testing"
        testing.mkdir()
        for item in TESTING.iterdir():
            if item.name != "static-check.sh":
                (testing / item.name).symlink_to(item)
        (testing / "static-check.sh").write_text("exit 0\n")
        self.integration = dev / "integration"
        self.integration.mkdir()
        modules = self.root / "agent/modules"
        (modules / "core").mkdir(parents=True)
        (modules / "core/foundation").symlink_to(TESTING.parents[1] / "modules/core/foundation")
        self.model = modules / "knowledge/ontology/model"
        self.model.mkdir(parents=True)
        (self.model / "manifest.yaml").write_text("kind: module\nname: knowledge/ontology/model\n")
        for package in ("distribution", "ontology/cli", "federation", "instance/document", "instance/cli", "ontology/query"):
            directory = modules / "knowledge" / package
            directory.mkdir(parents=True)
            (directory / "manifest.yaml").write_text(f"kind: module\nname: knowledge/{package}\n")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "base"]):
            subprocess.run(["git", *args], cwd=self.root, check=True)

    def affected(self, *args):
        return subprocess.run(["bash", "agent/dev/testing/run.sh", "--affected", *args],
                              cwd=self.root, capture_output=True, text=True,
                              env={**os.environ, "TEST_PYTHON": sys.executable})

    def test_installed_commands_select_module_runtime(self):
        for relative, expected in (
            ("federation/relationships.py", 1),
            ("ontology/cli/scripts/generate.py", 1),
            ("instance/cli/scripts/knowledge-evidence.py", 1),
            ("instance/cli/scripts/validate-knowledge.sh", 1),
            ("federation/relationships.py.bak", 0),
            ("ontology/query/query.py", 0),
        ):
            with self.subTest(relative=relative):
                path = self.root / "agent/modules/knowledge" / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                run = self.affected("--list")
                path.unlink()
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout.splitlines().count("test_module_runtime"),
                                 expected, run.stdout)
                self.assertNotIn("integration", run.stdout.splitlines())

    def test_model_lists_real_consumers(self):
        (self.model / "edge_rules.py").touch()
        run = self.affected("--list")
        self.assertEqual(run.returncode, 0, run.stderr)
        for name in ("ontology_generated", "ontology_paths_parity", "enterprise_domains",
                     "value_responsibility_03", "business_flows_04", "identity_migration_02"):
            self.assertIn("test_" + name, run.stdout.splitlines())
            self.assertTrue((TESTING.parent / "integration" / f"test_{name}.py").is_file())

    def test_stale_shapes_fail_in_isolated_consumer(self):
        shapes = TESTING.parents[1] / "modules/knowledge/ontology/model/generated/shapes.ttl"
        stale = shapes.read_text().replace("sh:targetClass ak:VS ", "sh:targetClass ak:RetiredVS ")
        self.assertNotEqual(stale, shapes.read_text())
        (self.model / "shapes.ttl").write_text(stale)
        (self.root / ".git/info/exclude").write_text("/agent/dev/integration/\n")
        selection = self.affected("--list")
        self.assertEqual(selection.returncode, 0, selection.stderr)
        for name in selection.stdout.splitlines():
            if name.startswith("test_"):
                (self.integration / f"{name}.py").write_text(
                    "import unittest\nclass Case(unittest.TestCase):\n    def test_ok(self): pass\n")
        (self.integration / "test_ontology_generated.py").write_text(f"""
import sys
import unittest
from pathlib import Path
sys.path[:0] = [{str(TESTING.parents[1])!r}, {str(TESTING.parent / 'integration')!r}]
import importlib.util
spec = importlib.util.spec_from_file_location("generated", {str(TESTING.parent / 'integration/test_ontology_generated.py')!r})
generated = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generated)
generated.GENERATED = Path({str(self.model)!r})
class Case(unittest.TestCase):
    test_stream_parent_shacl = generated.OntologyGeneratedArtifactsTests.test_stream_parent_shacl
""")
        gate = subprocess.run(["bash", "agent/dev/testing/local-gate.sh"], cwd=self.root,
                              capture_output=True, text=True, env={**os.environ, "TEST_PYTHON": sys.executable})
        self.assertEqual(gate.returncode, 1, gate.stderr)
        self.assertIn("False != True", gate.stdout)
        results = self.root.parent / "results"
        run = self.affected("--jobs", "1", "--results-dir", results)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("False != True", run.stdout)
        details = json.loads((results / "report.json").read_text())["results"][0]["details"]
        self.assertGreater(len(details["processes"]), 1)
        self.assertTrue(any(case.endswith("test_stream_parent_shacl") for case in details["collected"]))

    def test_change_groups_and_unknown_fallback(self):
        knowledge = self.model.parents[1]
        for path, names in (
            (self.model / "solution.py", ["solution_bootstrap_04", "product_landscape_09"]),
            (knowledge / "ontology/query/business_solution.py", ["order_identity_07"]),
            (knowledge / "federation/identity_contract.py", ["identity_handoff_06", "order_identity_07"]),
            (knowledge / "instance/document/identity_paths.py", ["enterprise_cutover_14", "identity_migration_02"]),
            (knowledge / "instance/cli/relations.py", ["enterprise_domains", "business_flows_04"]),
            (self.root / "enterprise/knowledge/chapter.md",
             ["enterprise_cutover_14", "enterprise_business_12", "order_journey_13"]),
        ):
            with self.subTest(path=path):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                run = self.affected("--list")
                path.unlink()
                self.assertEqual(run.returncode, 0, run.stderr)
                for name in names:
                    self.assertIn("test_" + name, run.stdout.splitlines())
        (self.root / "unknown").touch()
        self.assertIn("integration", self.affected("--list").stdout.splitlines())

    def test_local_gate_keeps_full_integration_for_nested_triggers(self):
        # A chapter alone selects consumers. Each historical trigger must widen it.
        chapter = self.root / "enterprise/chapter.md"
        chapter.parent.mkdir()
        chapter.touch()
        subprocess.run(["git", "add", "enterprise/chapter.md"], cwd=self.root, check=True)
        for suffix, expected in (
            (".docsconfig", "1"), ("sub/.docsconfig", "1"), (".docsconfig.bak", "0"),
            ("agent/dev/integration/check.py", "1"), ("agent/modules/sdx/check.py", "1"),
            ("agent/skills/example/check.py", "1"), ("bootstrap.sh", "1"),
            ("manifest.yaml", "1"), ("agent/dev/testing/run.sh", "1"),
            ("otheragent/skills/example/check.py", "0"),
        ):
            with self.subTest(suffix=suffix):
                path = chapter.parent / suffix
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                run = subprocess.run(
                    [sys.executable, TESTING / "affected.py", "--root", self.root],
                    cwd=self.root, capture_output=True, text=True, check=True,
                    env={**os.environ, "AFFECTED_LOCAL_GATE": "1"})
                path.unlink()
                self.assertIn("integration=" + expected, run.stdout.splitlines())

    def test_preflight_failure_records_incomplete_report_and_exit(self):
        for option, value in (("--affected-base", "no-such-revision"),
                              ("--suite", "module:missing:unknown")):
            with self.subTest(option=option):
                results = self.root.parent / option
                run = self.affected(option, value, "--results-dir", results)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(value, run.stderr)
                self.assertEqual(json.loads((results / "report.json").read_text()),
                                 {"complete": False, "results": []})
                self.assertEqual(int((results / "exit-code").read_text()), run.returncode)

    def test_list_does_not_create_results(self):
        results = self.root.parent / "listing"
        run = self.affected("--list", "--results-dir", results)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(results.exists())

    def test_staged_skill_survives_worktree_restore_alongside_chapter(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                            *args], cwd=self.root, check=True)

        skill = self.root / "agent/skills/example"
        tests = skill / "tests"
        tests.mkdir(parents=True)
        (skill / "manifest.yaml").write_text("kind: skill\nname: example\n")
        (tests / "test_example.py").touch()
        source = skill / "example.py"
        source.write_text("original = True\n")
        chapter = self.root / "enterprise/chapter.md"
        chapter.parent.mkdir()
        chapter.touch()
        git("add", ".")
        git("commit", "-qm", "fixture")
        source.write_text("original = False\n")
        git("add", str(source))
        git("restore", "--source=HEAD", "--worktree", str(source))
        chapter.write_text("# Chapter\n")
        run = subprocess.run([sys.executable, TESTING / "affected.py", "--root", self.root],
                             capture_output=True, text=True, check=True,
                             env={**os.environ, "AFFECTED_LOCAL_GATE": "1"})
        selection = dict(line.split("=", 1) for line in run.stdout.splitlines())
        self.assertIn("knowledge-validation", selection["suites"].split())
        self.assertIn("skill:example:example", selection["suites"].split())
        self.assertEqual(selection["integration"], "1")
