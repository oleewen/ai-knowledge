"""Black-box checks for independent Full coverage."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "preflight.py"


class Coverage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tests = self.root / "agent/skills/demo/tests"
        self.tests.mkdir(parents=True)
        (self.tests.parent / "manifest.yaml").write_text("kind: skill\nname: demo\n")
        (self.tests / "test_demo.py").write_text(
            "import unittest\nclass Demo(unittest.TestCase):\n    def test_one(self): pass\n")
        self.plan = "demo skill:demo:demo\n"

    def check(self, *args, error=None):
        run = subprocess.run([sys.executable, "-B", CLI, self.root, *args],
                             input=self.plan, timeout=3, capture_output=True, text=True)
        if error:
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(error, run.stderr)
        else:
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_skills_root_tests_are_not_package_tests(self):
        tests = self.root / "agent/skills/tests"
        tests.mkdir()
        (tests / "run.sh").write_text("payload\n")
        self.check()

    def test_package_tests_require_a_manifest(self):
        (self.root / "agent/skills/orphan/tests").mkdir(parents=True)
        self.check(error="orphan/manifest.yaml")

    def test_registration_fifo_is_rejected_without_waiting_for_a_writer(self):
        package = self.root / "agent/skills/other"
        package.mkdir()
        os.mkfifo(package / "manifest.yaml")
        self.check(error="manifest.yaml: expected regular file")
        os.mkfifo(self.tests / "suites.yaml")
        self.check(error="suites.yaml: expected regular file")

    def test_full_rejects_replacement_duplicate_and_missing_suite(self):
        for plan in ("demo skill:other:demo\n", self.plan * 2, ""):
            self.plan = plan
            self.check(error="skill:demo:demo")

    def test_historical_mapping_and_execution_need_real_case_ids(self):
        support = self.tests / "support"
        support.mkdir()
        (support / "baseline.json").write_text('{"tests":["old"]}')
        mapping = support / "test_ids.json"
        mapping.write_text('{"old":"test_demo.Demo.test_missing"}')
        self.check(error="test_demo.Demo.test_missing")
        case = "test_demo.Demo.test_one"
        mapping.write_text(json.dumps({"old": case}))
        self.check()
        logs = self.root / "logs"
        logs.mkdir()
        status = logs / "status.tsv"
        status.write_text("")
        self.check("--received", logs, error="skill:demo:demo")
        status.write_text("demo\t0\tlog\n")
        (logs / "demo.log.identity").write_text("skill:demo:demo\n")
        cases = logs / "demo.log.cases"
        cases.mkdir()
        record = cases / "result"
        record.write_text(json.dumps({"collected": [case], "timings": [{"id": "other"}]}))
        self.check("--received", logs, error=case)
        record.write_text(json.dumps({"collected": [case], "timings": [{"id": case}]}))
        self.check("--received", logs)

    def test_fifo_mapping_and_case_receipt_are_rejected_without_blocking(self):
        support = self.tests / "support"
        support.mkdir()
        (support / "baseline.json").write_text('{"tests":["old"]}')
        mapping = support / "test_ids.json"
        os.mkfifo(mapping)
        with self.subTest("mapping"):
            self.check("--plan-only", error="test_ids.json")
        mapping.rename(self.root / "pipe")
        mapping.write_text('{"old":"test_demo.Demo.test_one"}')
        logs = self.root / "logs"
        logs.mkdir()
        (logs / "demo.log.identity").write_text("skill:demo:demo\n")
        cases = logs / "demo.log.cases"
        cases.mkdir(parents=True)
        (logs / "status.tsv").write_text("demo\t0\tlog\n")
        os.mkfifo(cases / "blocked")
        self.check("--received", logs, error="blocked")

    def test_received_checks_actual_identity_even_for_unmanaged_suites(self):
        logs = self.root / "logs"
        logs.mkdir()
        (logs / "status.tsv").write_text("demo\t0\tlog\nsmoke\t0\tlog\n")
        self.plan += "smoke smoke\n"
        args = ("--repository", "smoke", "--received", logs)
        demo = logs / "demo.log.identity"
        smoke = logs / "smoke.log.identity"
        demo.write_text("smoke\n")
        smoke.write_text("skill:demo:demo\n")
        self.check(*args, error="skill:demo:demo")
        demo.write_text("skill:demo:demo\n")
        smoke.write_text("smoke\n")
        self.check(*args)

    def test_standard_plan_cannot_drop_or_replace_high_risk_acceptance(self):
        import shutil

        for path in ("agent/dev/testing", "agent/modules/core/foundation/scripts/lib"):
            shutil.copytree(CLI.parents[3] / path, self.root / path)
        sdd = self.tests.parent.parent / "sdd"
        shutil.copytree(self.tests, sdd / "tests")
        (sdd / "manifest.yaml").write_text("kind: skill\nname: sdd\n")
        support = sdd / "tests/support"
        support.mkdir()
        (support / "baseline.json").write_text('{"tests":["old"]}')
        (support / "test_ids.json").write_text('{"old":"test_demo.Demo.test_one"}')
        profile = self.root / "agent/dev/testing/repository/profiles.sh"
        original = profile.read_text()
        for replacement in ("", " unrelated"):
            with self.subTest(replacement=replacement):
                profile.write_text(original.replace(" high-risk-acceptance)", replacement + ")"))
                result = subprocess.run(["bash", "agent/dev/testing/run.sh", "--full",
                                         "--no-integration", "--strict", "--print-plan"],
                                        cwd=self.root, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("missing=['high-risk-acceptance']", result.stderr)

    def test_full_records_dispatched_target_under_original_label(self):
        import shutil

        for path in ("agent/dev/testing", "agent/modules/core/foundation/scripts/lib"):
            shutil.copytree(CLI.parents[3] / path, self.root / path,
                            ignore=shutil.ignore_patterns("manifest.yaml", "tests"))
        testing = self.root / "agent/dev/testing"
        with (testing / "repository/profiles.sh").open("a") as stream:
            stream.write('\nrun_suite() { record_identity "$1"; echo OK; }\n')
        for name in ("sdd", "other"):
            package = self.tests.parent.parent / name
            shutil.copytree(self.tests, package / "tests")
            (package / "manifest.yaml").write_text(f"kind: skill\nname: {name}\n")
        support = self.tests.parent.parent / "sdd/tests/support"
        support.mkdir()
        (support / "baseline.json").write_text('{"tests":["old"]}')
        (support / "test_ids.json").write_text('{"old":"test_demo.Demo.test_one"}')
        # This miniature project has no architecture or install consumers.
        runner = testing / "run.sh"
        script = runner.read_text().replace('extra=(--consumers "${AFFECTED_BASE_ARGS[@]}")',
                                            'extra=(--plan-only)')
        for jobs in ("1", "2"):
            for swap in (False, True):
                with self.subTest(jobs=jobs, swap=swap):
                    runner.write_text(script.replace('--suite "$key"',
                        '--suite "${key//demo/other}"') if swap else script)
                    result = subprocess.run(["bash", runner, "--full", "--no-integration",
                                             "--jobs", jobs], cwd=self.root,
                                            capture_output=True, text=True, timeout=20)
                    if swap:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("received: missing=[('demo', 'skill:demo:demo')]", result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_unknown_dependency_identifies_owner_and_target(self):
        with (self.tests.parent / "manifest.yaml").open("a") as stream:
            stream.write("dependencies: {unknown: '*'}\n")
        self.check("--consumers", error="agent/skills/demo/manifest.yaml -> unknown")

    def test_module_cannot_depend_on_skill(self):
        module = self.root / "agent/modules/bad"
        module.mkdir(parents=True)
        (module / "manifest.yaml").write_text(
            "kind: module\nname: bad\nversion: 1.0.0\ndependencies: {demo: '*'}\n")
        self.check("--consumers", error="modules/bad")

    def test_missing_install_consumer_is_a_gap(self):
        self.check("--consumers", error="33_manifest_reference_indexes.sh")

    def test_direct_integration_stops_before_first_case_if_sdd_is_absent(self):
        import shutil

        source = CLI.parents[3]
        for path in ("agent/dev/testing", "agent/modules/core/foundation/scripts/lib"):
            shutil.copytree(source / path, self.root / path)
        integration = self.root / "agent/dev/integration"
        integration.mkdir()
        marker = self.root / "started"
        (integration / "test_probe.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
        result = subprocess.run(["bash", "agent/dev/testing/run.sh", "--suite", "integration"],
                                cwd=self.root, capture_output=True, text=True)
        self.assertFalse(marker.exists(), result.stdout)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("skill:sdd:sdd", result.stderr)

    def test_package_declaring_tests_cannot_lose_its_entire_directory(self):
        package = self.root / "agent/skills/lost"
        package.mkdir()
        (package / "manifest.yaml").write_text(
            "kind: skill\nname: lost\ndistribution: {dev: [tests]}\n")
        self.check(error="skills/lost/tests")

    def test_full_cannot_swap_labels_between_package_and_repository(self):
        self.plan = "smoke skill:demo:demo\ndemo smoke\n"
        self.check("--repository", "smoke", error="smoke skill:demo:demo")

    def test_print_plan_does_not_import_managed_tests(self):
        import shutil

        for path in ("agent/dev/testing", "agent/modules/core/foundation/scripts/lib"):
            shutil.copytree(CLI.parents[3] / path, self.root / path)
        tests = self.root / "agent/skills/sdd/tests"
        support = tests / "support"
        support.mkdir(parents=True)
        (tests.parent / "manifest.yaml").write_text("kind: skill\nname: sdd\n")
        (support / "baseline.json").write_text('{"tests":["old"]}')
        (support / "test_ids.json").write_text('{"old":"test_probe.Probe.test_ok"}')
        marker = self.root / "imported"
        (tests / "test_probe.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
            "import unittest\nclass Probe(unittest.TestCase):\n    def test_ok(self): pass\n")
        result = subprocess.run(["bash", "agent/dev/testing/run.sh", "--full", "--strict",
                                 "--no-integration", "--print-plan"], cwd=self.root,
                                capture_output=True, text=True)
        self.assertFalse(marker.exists())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sdd skill:sdd:sdd", result.stdout.splitlines())
