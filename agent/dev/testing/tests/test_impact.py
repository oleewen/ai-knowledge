"""Public CLI regression samples for local impact selection."""
import json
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
            (cases / "check.sh").write_text("echo passed\n")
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

    def test_split_reports_require_same_round_and_baseline(self):
        batch = self.root / ".git"
        env = dict(os.environ, TEST_ROUND_ID="r", TEST_BASELINE="b",
                   AFFECTED_FULL_REPORT=str(batch / "full/report.json"))

        def publish(name, labels, **overrides):
            folder = batch / name
            folder.mkdir(exist_ok=True)
            (folder / "results.tsv").write_text("suite\texit_code\tlog\n")
            plan, status = [], []
            for label in labels:
                key = label if label == "integration" else f"skill:{label}:{label}"
                log = folder / f"{label}.log"
                log.write_text("Ran 1 test in 0.1s\nOK\n")
                if label == "integration":
                    cases = folder / "integration.log.cases"
                    cases.mkdir(exist_ok=True)
                    (cases / "1").write_text(json.dumps({
                        "collected": ["Case.test"], "skipped": [], "exit_code": 0,
                        "timings": [{"id": "Case.test", "passed": True,
                                     "passed_subtests": 0, "duration_ms": 1}]}))
                plan.append(f"{label} {key}\n")
                status.append(f"{label}\t0\t{log}\t1\t1\n")
            (folder / "plan").write_text("".join(plan))
            (folder / "status.tsv").write_text("".join(status))
            subprocess.run([sys.executable, HERE / "reporting.py", folder, folder],
                           env={**env, **overrides}, check=True, capture_output=True)

        publish("full", ["demo", "reader", "leaf", "install"])
        for overrides, mode in [(None, "full"), ({}, "affected"),
                                ({"TEST_ROUND_ID": "other"}, "full"),
                                ({"TEST_BASELINE": "other"}, "full")]:
            with self.subTest(overrides=overrides):
                if overrides is not None:
                    publish("integration", ["integration"], **overrides)
                result = subprocess.run([sys.executable, HERE / "affected.py", "--root",
                                         self.root, "--candidate"], env=env,
                                        capture_output=True, text=True)
                self.assertIn("mode=" + mode, result.stdout, result.stderr)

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

    def test_local_gate_selects_whole_implicit_suite_after_rename(self):
        self.title.rename(self.title.with_name("new.md"))
        result = self.plan()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("skill:install:install", result.stdout)
        self.assertNotIn("check.sh", result.stdout)
        self.assertIn("integration=1", result.stdout)

    def test_project_gate_cannot_lose_required_checks(self):
        (self.root / "agent/dev/architecture").mkdir(parents=True)
        result = self.plan("--repository", "bootstrap")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("high-risk-acceptance", result.stderr)

    def test_local_gate_rejects_old_runner_without_case_receipts(self):
        import shutil
        testing = self.root / "agent/dev/testing"
        shutil.copytree(HERE, testing)
        lib = Path("agent/modules/core/foundation/scripts/lib")
        shutil.copytree(HERE.parents[2] / lib, self.root / lib)
        (testing / "static-check.sh").write_text("exit 0\n")
        (testing / "repository/profiles.sh").write_text(
            "REPOSITORY_QUICK=()\nrun_suite() { echo integration; }\n")
        integration = testing.parent / "integration"
        integration.mkdir()
        (integration / "test_one.py").write_text(
            "import unittest\nclass Case(unittest.TestCase):\n    def test_one(self): pass\n")
        self.commit()
        self.title.write_text("# Updated\n")

        def gate():
            return subprocess.run(["bash", testing / "local-gate.sh"], cwd=self.root,
                                  capture_output=True, text=True,
                                  env={**os.environ, "TEST_PYTHON": sys.executable})

        valid = gate()
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
        # An old executor exits successfully without ever running the requested suite.
        wrapper = testing / "run.sh"
        wrapper.write_text(wrapper.read_text().replace(
            'run_package --suite "$key"', 'echo old-executor'))
        self.commit()
        self.title.write_text("# Changed again\n")
        skipped = gate()
        self.assertNotEqual(skipped.returncode, 0, skipped.stdout)
        self.assertIn("check.sh", skipped.stderr)

    def test_regular_affected_also_honors_whole_suite_rules(self):
        self.config.write_text(self.config.read_text().replace("        cases: [check.sh]\n", ""))
        self.commit()
        self.title.write_text("# Normal\n")
        result = subprocess.run([sys.executable, HERE / "affected.py", "--root", self.root],
                                capture_output=True, text=True, env={**os.environ, "AFFECTED_LOCAL_GATE": "0"})
        self.assertIn("skill:install:install", result.stdout)

    def gotchas_checkout(self):
        sdd = self.skills / "sdd"
        support = sdd / "tests/support"
        support.mkdir(parents=True)
        (support / "baseline.json").write_text('{"tests":["old"]}')
        (support / "test_ids.json").write_text('{"old":"Case.required"}')
        (sdd / "tests/suites.yaml").write_text("suites: [{id: sdd, runner: unittest, path: .}]")
        (sdd / "manifest.yaml").write_text("kind: skill\nname: sdd\n")
        title = sdd / "references/gotchas.md"
        title.parent.mkdir()
        title.write_text("# Original\n")
        installer = self.skills / "agent-install"
        (self.skills / "install").rename(installer)
        (installer / "manifest.yaml").write_text("kind: skill\nname: agent-install\n")
        config = installer / "tests/suites.yaml"
        (installer / "tests/cases/33_manifest_reference_indexes.sh").write_text("echo passed")
        config.write_text(config.read_text().replace("check.sh", "33_manifest_reference_indexes.sh")
                          .replace("demo/**", "sdd/references/**")
                          .replace("id: install", "id: agent-install"))
        self.commit()
        return config, title

    def test_ticket_integration_does_not_run_full_consumers(self):
        import shutil
        from unittest.mock import patch
        from agent.dev.testing.regression import Gate

        # This checkout has its own runner and never invokes the parent suites.
        env = patch.dict(os.environ, AGENT_REGRESSION_ACTIVE="", TEST_PYTHON=sys.executable,
                         PYTHON=sys.executable)
        env.start()
        self.addCleanup(env.stop)
        self.gotchas_checkout()
        testing = self.root / "agent/dev/testing"
        shutil.copytree(HERE, testing, ignore=shutil.ignore_patterns("tests"))
        lib = Path("agent/modules/core/foundation/scripts/lib")
        shutil.copytree(HERE.parents[2] / lib, self.root / lib)
        with (testing / "repository/profiles.sh").open("a") as stream:
            stream.write('\nrun_suite() { echo OK; }\n')
        probe = testing / "preflight.py"
        probe.write_text(probe.read_text().replace('if __name__ == "__main__":',
            'if __name__ == "__main__":\n'
            '    with Path(".git/probes").open("a") as log: print(*sys.argv[1:], file=log)'))
        (self.skills / "sdd/tests/test_demo.py").write_text(
            "import unittest\nclass Case(unittest.TestCase):\n"
            "    def test_required(self): pass\n")
        (self.skills / "sdd/tests/support/test_ids.json").write_text(
            '{"old":"test_demo.Case.test_required"}')
        integration = testing.parent / "integration"
        integration.mkdir()
        (integration / "test_one.py").write_text(
            "import unittest\nfrom pathlib import Path\nclass Case(unittest.TestCase):\n"
            "    def test_run(self): Path(__file__).parents[3].joinpath('.git/ran').touch()\n")
        path = self.skills / "sdd/scripts/lib/verify.py"
        path.parent.mkdir(parents=True)
        path.touch()
        (self.root / ".gitignore").write_text(".agent-regression/\n")
        self.commit()
        path.write_text("# only change\n")
        gate = Gate(self.root)
        trace = self.root / ".git/probes"
        trace.touch()
        ran = self.root / ".git/ran"

        def consumers():
            return [line for line in trace.read_text().splitlines() if "--consumers" in line]

        self.assertEqual("affected", gate.ticket_preflight("HEAD"))
        self.assertTrue(ran.exists())
        self.assertEqual([], consumers())
        ran.rename(self.root / ".git/ticket")
        state = gate.ensure(targets=["development"], base="HEAD")
        self.assertFalse(state["ready"])
        self.assertTrue(ran.exists())
        self.assertEqual([], consumers())
        standalone = subprocess.run(["bash", testing / "run.sh", "--suite", "integration"],
                                    cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(standalone.returncode, 0)
        self.assertEqual(1, len(consumers()))
        self.assertIn("--project", consumers()[0])
        (self.root / "unknown").touch()
        with self.assertRaisesRegex(ValueError, "回归预检失败"):
            gate.ticket_preflight("HEAD")
        self.assertEqual(2, len(consumers()))
        self.assertIn("--project", consumers()[1])

    def test_committed_missing_or_weakened_installer_contract_blocks_both_phases(self):
        config, title = self.gotchas_checkout()
        original = config.read_text()
        for bad in (original.split("    affected:")[0],
                    original.replace("references/**", "references/gotchas.md"),
                    original.replace("33_manifest_reference_indexes.sh", "check.sh")):
            config.write_text(bad)
            self.commit()
            title.write_text("# Changed")
            for phase in ("--candidate", "local"):
                with self.subTest(rule=bad, phase=phase):
                    result = subprocess.run(
                        [sys.executable, HERE / "affected.py", "--root", self.root]
                        + (["--candidate"] if phase == "--candidate" else []),
                        env=dict(os.environ, AFFECTED_LOCAL_GATE=str(int(phase == "local"))),
                        capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertIn("agent-install/tests/suites.yaml", result.stderr)
            result = self.verify_gotchas(["skill:sdd:sdd"])
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("agent-install/tests/suites.yaml", result.stderr)
            title.write_text("# Original\n")

    def verify_gotchas(self, suites):
        folder = self.root / ".git"
        (folder / "log").write_text("case-passed check.sh\ncase-passed 33_manifest_reference_indexes.sh\n")
        checks = ["bash-guard", "shared-runtime", "test-core", "testing-tests",
                  "link-reachable", "bootstrap", "evaluation-routing",
                  "high-risk-acceptance", "integration"]
        keys = checks + suites
        rows = [{"identity": key, "status": "PASS", "execution": {"recorded": True},
                 "verification": {"valid": True}, "evidence": {"artifact": "log"}}
                for key in keys]
        if "skill:sdd:sdd" in suites:
            rows[len(checks)]["details"] = {
                "collected": ["Case.required"],
                "processes": [{"timings": [{"id": "Case.required"}]}]}
        (folder / "report.json").write_text(json.dumps({"results": rows}))
        return subprocess.run(
            [sys.executable, HERE / "affected.py", "--root", self.root,
             "--verify-local", folder], input="".join(f"{key} {key}\n" for key in keys),
            capture_output=True, text=True)

    def test_gotchas_plan_and_receipts_cannot_jointly_drop_or_swap_suites(self):
        _, title = self.gotchas_checkout()
        title.write_text("# Changed\n")
        required = ["skill:sdd:sdd", "skill:agent-install:agent-install"]
        for suites in (required, [], ["skill:reader:reader", "skill:leaf:leaf"]):
            with self.subTest(suites=suites):
                result = self.verify_gotchas(suites)
                if suites == required:
                    self.assertEqual(result.returncode, 0, result.stderr)
                else:
                    self.assertEqual(result.returncode, 2, result.stderr)
                    for key in required:
                        self.assertIn(key, result.stderr)

    def test_truncated_plan_cannot_hide_missing_project_checks(self):
        (self.root / "agent/dev/architecture").mkdir(parents=True)
        report = self.root / ".git/report.json"
        report.write_text('{"results":[{"identity":"bootstrap","status":"PASS",'
                          '"execution":{"recorded":true},"verification":{"valid":true}}]}')
        result = subprocess.run([sys.executable, HERE / "affected.py", "--root", self.root,
                                 "--verify-local", report.parent], input="bootstrap bootstrap\n",
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("high-risk-acceptance", result.stderr)

    def test_managed_case_collected_but_not_executed_blocks_gate(self):
        support = self.skills / "demo/tests/support"
        support.mkdir()
        (support / "test_ids.json").write_text('{"old":"Case.required"}')
        (support / "baseline.json").write_text('{"tests":["old"]}')
        (self.skills / "demo/tests/suites.yaml").write_text(
            "suites: [{id: demo, runner: unittest, path: .}]\n")
        report = self.root / ".git/report.json"
        report.write_text('{"results":[{"identity":"skill:demo:demo","status":"PASS",'
                          '"execution":{"recorded":true},"verification":{"valid":true},'
                          '"details":{"collected":["Case.required"],"processes":[]}}]}')
        result = subprocess.run([sys.executable, HERE / "affected.py", "--root", self.root,
                                 "--verify-local", report.parent], input="demo skill:demo:demo\n",
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Case.required", result.stderr)
