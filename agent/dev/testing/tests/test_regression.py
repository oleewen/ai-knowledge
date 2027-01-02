"""Exercise the real planner, runner, publisher and gate in a tiny checkout."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import io
import json
import runpy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]


class TinyCheckout:
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        for name in ("agent/dev/testing", "agent/modules/core/foundation/scripts/lib"):
            shutil.copytree(ROOT / name, self.repo / name, ignore=shutil.ignore_patterns("tests"))
        self.testing = self.repo / "agent/dev/testing"
        self.rules = self.testing / "repository/profiles.sh"
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { echo OK; }\n')
        self.case = self.repo / "agent/dev/integration/test_example.py"
        self.case.parent.mkdir()
        self.case.write_text("import unittest\nclass Example(unittest.TestCase):\n"
                             "    def test_ok(self): self.assertTrue(True)\n")
        env = patch.dict(os.environ, PYTHON=sys.executable, TEST_PYTHON=sys.executable)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("AGENT_REGRESSION_ACTIVE", None)


class Regression(TinyCheckout, unittest.TestCase):
    def test_inspect(self):
        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression"]

        def query(*args):
            return subprocess.run(cmd + list(args), cwd=self.repo, text=True, capture_output=True)

        result = query("--inspect")
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(result.stdout)
        self.assertFalse(state["ready"])
        self.assertEqual([("smoke", "missing"), ("integration", "missing")],
                         [(c["identity"], c["status"]) for c in state["checks"]])
        self.assertEqual(state, json.loads(query("--preflight").stdout))
        self.assertFalse((self.repo / ".agent-regression").exists())
        self.assertNotEqual(query("--inspect", "--preflight").returncode, 0)

    def candidate_manifest(self):
        parser = Path("agent/modules/core/development/packaging/__init__.py")
        (self.repo / parser).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / parser, self.repo / parser)
        from agent.dev.testing.sdd_compatibility import CANDIDATE

        for name in CANDIDATE:
            directory = "skills" if name == "sdd" else "modules"
            relative = Path("agent") / directory / name / "manifest.yaml"
            (self.repo / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, self.repo / relative)
        return self.repo / "agent/skills/sdd/manifest.yaml"

    def test_candidate_rejects_invalid_manifest(self):
        manifest = self.candidate_manifest()
        original = manifest.read_text()
        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression", "--inspect",
               "--target", "release"]
        for key, text in (
            ("version", "version: 2026.1231.1\n" + original),
            ("dependency", original.replace("dependencies:\n", "dependencies:\n"
                                            "  core/foundation/common/git: invalid\n")),
            ("export", original.replace("exports:\n", "exports:\n  entry: other.md\n")),
            ("schema", original.replace("schema: 2", "schema: 1")),
        ):
            with self.subTest(key=key):
                manifest.write_text(text)
                self.commit_fixture()
                candidate = json.loads(subprocess.check_output(cmd, cwd=self.repo))["candidate"]
                self.assertEqual("unknown", candidate["packages"]["sdd"]["status"])
                self.assertEqual("unknown", candidate["status"])

    def test_inspect_release_candidate(self):
        from agent.dev.testing.sdd_compatibility import CANDIDATE

        manifest = self.candidate_manifest()
        # Replay the two sides of 92ec810b independently of later version bumps.
        declaration = self.testing / "sdd_compatibility.py"
        version = CANDIDATE["sdd"][0]
        declaration.write_text(declaration.read_text().replace(
            f'"sdd": ("{version}"', '"sdd": ("2027.0102.1"'))
        manifest.write_text(manifest.read_text().replace(version, "2026.1231.1"))
        self.commit_fixture()
        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression", "--inspect",
               "--target", "release", "--target", "source-install"]
        state = json.loads(subprocess.check_output(cmd, cwd=self.repo))
        candidate = state["candidate"]
        self.assertEqual(str(self.repo.resolve()), candidate["worktree"])
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.repo, text=True)
        self.assertEqual(head.strip(), candidate["clean_commit"])
        self.assertEqual("conflict", candidate["status"])
        self.assertEqual({"version": {"expected": "2027.0102.1", "actual": "2026.1231.1"}},
                         candidate["packages"]["sdd"]["differences"])
        self.assertIn("core/foundation/common/git", candidate["packages"]["sdd"]["dependencies"])
        self.assertEqual(["packages", "destination", "environment", "approval"],
                         candidate["install_unknown"])
        self.assertFalse((self.repo / ".agent-regression").exists())

        original = manifest.with_name("outside.yaml")
        manifest.rename(original)
        manifest.symlink_to(original)
        unknown = json.loads(subprocess.check_output(cmd, cwd=self.repo))["candidate"]
        self.assertIsNone(unknown["clean_commit"])
        self.assertEqual("unknown", unknown["packages"]["sdd"]["status"])

    def test_inspect_invalid(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        evidence = gate.ensure()
        self.assertTrue(gate.inspect()["ready"])
        report = gate.root / evidence["round_id"] / "full/report.json"
        data = json.loads(report.read_bytes())
        for result, expected in [("SKIP", "skipped"), ("FAIL", "failed"), (None, "invalid")]:
            data["results"][0]["status"] = result
            report.write_text(json.dumps(data) if result else "{")
            before = report.stat().st_mtime_ns
            state = gate.inspect()
            self.assertFalse(state["ready"])
            self.assertEqual([expected, "passed"], [c["status"] for c in state["checks"]])
            self.assertEqual(before, report.stat().st_mtime_ns)
            self.assertEqual(["full"], gate.preview()["missing"])

    def test_invalid_round_keeps_reason(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        gate.ensure()
        path = gate.root / "current.json"
        receipt = json.loads(path.read_bytes())
        for invalid in ("../outside", "", None, 123):
            with self.subTest(round_id=invalid):
                receipt["round_id"] = invalid
                path.write_text(json.dumps(receipt))
                before = path.stat().st_mtime_ns
                state = gate.inspect()
                self.assertFalse(state["ready"])
                self.assertEqual("", state["round_id"])
                self.assertEqual(["round"], state["changes"])
                self.assertEqual([("invalid", "round", "")] * 2,
                                 [(c["status"], c["reason"], c["evidence"]) for c in state["checks"]])
                self.assertEqual(before, path.stat().st_mtime_ns)

        receipt["inputs"]["plan"] = "stale"
        path.write_text(json.dumps(receipt))
        self.assertEqual(["plan", "round"], gate.inspect()["changes"])

    def test_inspect_targets(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        gate.ensure()
        state = gate.inspect(targets=["release", "source-install"], required=["smoke", "extra", "extra"])
        self.assertTrue(state["ready"])
        checks = {row["identity"]: row for row in state["checks"]}
        self.assertEqual(len(checks), len(state["checks"]))
        self.assertEqual(["release", "source-install", "targeted"], checks["smoke"]["required_by"])
        self.assertEqual({"extra", "architecture", "install", "combination", "release-approval",
                          "target-preview", "source-checks", "install-approval", "locked-recheck"},
                         {key for key, row in checks.items() if row["status"] == "planned"})
        self.assertEqual(["--suite", "extra"], checks["extra"]["command"][-2:])

    def commit_fixture(self):
        (self.repo / ".gitignore").write_text(".agent-regression/\n")
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                        "commit", "-qm", "fixture"], cwd=self.repo, check=True)

    def test_only_complete_rounds_run_full_preflight(self):
        from agent.dev.testing.regression import Gate
        with self.rules.open("a") as stream:
            stream.write('echo "$@" >> "$ROOT/.git/dispatch"\n')
        self.commit_fixture()
        (self.testing / "smoke").mkdir()
        (self.testing / "smoke/change").touch()
        gate = Gate(self.repo)
        trace = self.repo / ".git/dispatch"

        def preflights():
            return [line for line in trace.read_text().splitlines() if line.startswith("--preflight")]

        result = gate.ensure(targets=["development"], base="HEAD")
        self.assertEqual([("smoke", "passed", "execute")],
                         [(c["identity"], c["status"], c["source"]) for c in result["checks"]])
        self.assertEqual([], preflights())
        self.assertTrue(gate.ensure()["ready"])
        self.assertEqual(["--preflight"], preflights())
        (self.repo / "unknown").touch()
        self.assertTrue(gate.ensure(targets=["development"], base="HEAD")["ready"])
        self.assertEqual(["--preflight", "--preflight --affected-base HEAD"], preflights())

    def test_development_checks_reverts_since_last_verified_commit(self):
        from agent.dev.testing.regression import Gate
        for name in ("one", "two", "three"):
            module = self.repo / "agent/modules" / name
            tests = module / "tests"
            tests.mkdir(parents=True)
            (module / "manifest.yaml").write_text(f"kind: module\nname: {name}\n")
            (tests / "suites.yaml").write_text(
                f"suites:\n  - id: {name}\n    runner: unittest\n    path: .\n")
            shutil.copy(self.case, tests)
            (module / "value.py").write_text("value = 0\n")
        self.commit_fixture()
        start = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.repo, text=True).strip()
        options = dict(targets=["development"], base=start)
        modules = self.repo / "agent/modules"
        one = modules / "one/value.py"
        one.write_text("value = 1\n")
        self.commit_fixture()
        verified = Gate(self.repo).ensure(**options)
        one.write_text("value = 0\n")
        (modules / "two/value.py").write_text("value = 2\n")
        self.commit_fixture()
        expected = {"smoke", "module:one:one", "module:two:two"}
        plan = Gate(self.repo).inspect(**options)
        self.assertEqual(expected, {c["identity"] for c in plan["checks"]})
        report = self.repo / verified["checks"][0]["evidence"]
        original = report.read_bytes()
        report.write_bytes(original + b" ")
        fallback = Gate(self.repo).inspect(**options)
        self.assertEqual(expected, {c["identity"] for c in fallback["checks"]})
        self.assertTrue(all(c["source"] == "not_run" for c in fallback["checks"]))
        report.write_bytes(original)
        result = Gate(self.repo).ensure(**options)
        self.assertEqual(expected, {c["identity"] for c in result["checks"] if c["source"] == "execute"})
        self.assertFalse(result["ready"])

    def test_development_executes_only_affected_and_project_checks(self):
        from agent.dev.testing.regression import Gate
        tests = self.repo / "agent/modules/example/nested/tests"
        tests.mkdir(parents=True)
        (tests.parent / "manifest.yaml").write_text("kind: module\nname: example/nested\n")
        (tests / "suites.yaml").write_text(
            "suites:\n  - id: custom\n    runner: unittest\n    path: .\n")
        shutil.copy(self.case, tests)
        self.case.write_text("raise AssertionError('unrelated integration')\n")
        self.commit_fixture()
        (tests.parent / "example.py").write_text("value = 1\n")
        gate = Gate(self.repo)
        options = dict(targets=["development"], base="HEAD")
        result = gate.ensure(**options)
        self.assertEqual({"smoke", "module:example/nested:custom"},
                         {c["identity"] for c in result["checks"] if c["source"] == "execute"})
        self.assertFalse(result["ready"])
        self.assertFalse(gate.preview()["ready"])
        self.assertEqual(["reuse", "reuse"], [c["source"] for c in gate.inspect(**options)["checks"]])

    def test_development_runs_selected_consumer_cases(self):
        from agent.dev.testing.regression import Gate
        module = self.repo / "agent/modules/knowledge/indexing/example"
        module.mkdir(parents=True)
        (module / "manifest.yaml").write_text("kind: module\nname: knowledge/indexing/example\n")
        for name in ("enterprise_cutover_14", "enterprise_business_12", "enterprise_data_11",
                     "product_landscape_09", "application_principles_10", "platform_08",
                     "order_journey_13"):
            shutil.copy(self.case, self.case.with_name(f"test_{name}.py"))
        self.case.write_text("raise AssertionError('unrelated integration')\n")
        self.commit_fixture()
        (module / "example.py").write_text("value = 1\n")
        result = Gate(self.repo).ensure(targets=["development"], base="HEAD")
        self.assertEqual({"smoke", "affected-consumers"},
                         {c["identity"] for c in result["checks"] if c["status"] == "passed"})

        consumer = next(c for c in result["checks"] if c["identity"] == "affected-consumers")
        report = json.loads((self.repo / consumer["evidence"]).read_text())
        self.assertEqual(7, len(report["results"][0]["details"]["collected"]))
        self.case.with_name("test_platform_08.py").write_text("raise AssertionError('selected')\n")
        self.commit_fixture()
        (module / "example.py").write_text("value = 2\n")
        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
            Gate(self.repo).ensure(targets=["development"], base="HEAD")

    def test_missing_or_divergent_start_expands_development_plan(self):
        from agent.dev.testing.regression import Gate
        self.commit_fixture()
        (self.testing / "smoke").mkdir()
        (self.testing / "smoke/change").touch()
        other = subprocess.check_output(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
             "commit-tree", "HEAD^{tree}", "-m", "unrelated"], cwd=self.repo, text=True).strip()
        for base in (None, other):
            with self.subTest(base=base):
                plan = Gate(self.repo).inspect(targets=["development"], base=base)
                self.assertEqual(["full", "integration"], [c["suite"] for c in plan["checks"]])

    def test_development_unknown_base_or_path_requires_complete_round(self):
        from agent.dev.testing.regression import Gate
        self.commit_fixture()
        gate = Gate(self.repo)
        for base in ("missing-revision", "HEAD"):
            with self.subTest(base=base):
                (self.repo / "unknown").write_text(base)
                result = gate.ensure(targets=["development"], base=base)
                self.assertTrue(result["ready"])
                self.assertEqual(["full", "integration"], [c["suite"] for c in result["checks"]])
                self.assertTrue(all(c["source"] == "execute" for c in result["checks"]))

    def test_development_with_release_still_requires_integration(self):
        from agent.dev.testing.regression import Gate
        self.commit_fixture()
        (self.testing / "smoke").mkdir()
        (self.testing / "smoke/change").touch()
        gate = Gate(self.repo)
        self.assertFalse(gate.ensure(targets=["development"], base="HEAD")["ready"])
        result = gate.ensure(targets=["development", "release"], base="HEAD")
        self.assertTrue(result["ready"])
        self.assertEqual(["release"], result["checks"][1]["required_by"])
        self.assertEqual("integration", result["checks"][1]["identity"])
        self.assertEqual("planned", result["checks"][-1]["status"])

    def test_inspect_development(self):
        from agent.dev.testing.regression import Gate
        self.commit_fixture()
        state = Gate(self.repo).inspect(targets=["development"], base="HEAD")
        checks = {row["identity"]: row for row in state["checks"]}
        self.assertIn("project", checks["smoke"]["required_by"])
        self.assertIn("affected", checks["integration"]["required_by"])
        self.assertFalse(state["ready"])

        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression",
               "--target", "development", "--affected-base", "HEAD"]
        self.assertEqual(state, json.loads(subprocess.check_output([*cmd, "--preflight"], cwd=self.repo)))
        result = json.loads(subprocess.check_output(cmd, cwd=self.repo))
        self.assertEqual([(c["identity"], c["required_by"]) for c in state["checks"]],
                         [(c["identity"], c["required_by"]) for c in result["checks"]])

    def test_targeted_unknown(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        gate.ensure()
        for name in ("unknown", "../run.sh", "release-approval"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                gate.ensure(required=[name])

    def test_targeted_explicit(self):
        from agent.dev.testing.regression import Gate
        tests = self.repo / "agent/modules/example/nested/tests"
        tests.mkdir(parents=True)
        (tests.parent / "manifest.yaml").write_text("kind: module\nname: example/nested\n")
        (tests / "suites.yaml").write_text(
            "suites:\n  - id: custom\n    runner: unittest\n    path: .\n    tags: [explicit]\n")
        shutil.copy(self.case, tests)
        gate = Gate(self.repo)
        gate.ensure()
        identity = "module:example/nested:custom"
        required = ["custom", identity]
        state = gate.ensure(required=required)
        self.assertEqual(["reuse", "reuse", "execute"], [c["source"] for c in state["checks"]])
        check = state["checks"][-1]
        self.assertEqual(identity, check["identity"])
        report = self.repo / check["evidence"]
        report.write_bytes(report.read_bytes() + b" ")
        self.assertEqual("invalid", gate.inspect(required=required)["checks"][-1]["status"])
        report.write_text("{")
        self.assertEqual("invalid", gate.inspect(required=required)["checks"][-1]["status"])
        self.assertEqual("{", report.read_text())
        self.assertEqual("execute", gate.ensure(required=required)["checks"][-1]["source"])
        (tests / self.case.name).write_text("import unittest\n@unittest.skip('skip')\n"
                                            "class Example(unittest.TestCase):\n    def test_a(self): pass\n")
        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
            gate.ensure(required=required)

    def test_target_plan_across_entries(self):
        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression",
               "--target", "release", "--target", "source-install", "--target", "release",
               "--require-suite", "smoke", "--require-suite", "extra"]

        def query(*args):
            return json.loads(subprocess.check_output([*cmd, *args], cwd=self.repo))

        extra = self.testing / "extra"
        extra.mkdir()
        (extra / "run.sh").write_text("echo OK\n")
        self.rules.write_text("REPOSITORY_QUICK=(smoke)\n"
                              'run_suite() { echo "$1" >> .agent-regression/runs; echo OK; }\n')
        plan = query("--inspect")
        self.assertEqual(plan, query("--preflight"))
        self.assertFalse((self.repo / ".agent-regression").exists())
        result = query()
        self.assertEqual(["release", "source-install"], result["scope"])
        self.assertTrue(result["ready"])
        self.assertEqual(plan["checks"][3:], result["checks"][3:])
        self.assertEqual(["execute", "execute"], [c["source"] for c in result["checks"][:2]])
        extra_check = result["checks"][2]
        self.assertEqual(("passed", "execute"), (extra_check["status"], extra_check["source"]))
        self.assertTrue((self.repo / extra_check["evidence"]).is_file())
        for row in result["checks"][3:]:
            self.assertEqual(("planned", "not_run"), (row["status"], row["source"]))
        reused = query()
        self.assertEqual("reuse", reused["checks"][2]["source"])
        self.assertEqual(["smoke", "extra"], (self.repo / ".agent-regression/runs").read_text().splitlines())
        self.assertEqual(reused, query("--inspect"))
        self.assertEqual(reused, query("--preflight"))

    def test_inspect_execution(self):
        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression"]
        first = json.loads(subprocess.check_output(cmd, cwd=self.repo))
        reused = json.loads(subprocess.check_output(cmd, cwd=self.repo))
        self.assertEqual(reused, json.loads(subprocess.check_output(cmd + ["--inspect"], cwd=self.repo)))
        self.assertEqual(["execute", "execute"], [row["source"] for row in first["checks"]])
        self.assertEqual(["reuse", "reuse"], [row["source"] for row in reused["checks"]])

    def test_inspect_mixed_results(self):
        from agent.dev.testing.regression import Gate
        self.rules.write_text("REPOSITORY_QUICK=(smoke second)\nrun_suite() { echo OK; }\n")
        gate = Gate(self.repo)
        evidence = gate.ensure()
        report = gate.root / evidence["round_id"] / "full/report.json"
        data = json.loads(report.read_bytes())
        data["results"][1]["status"] = "FAIL"
        report.write_text(json.dumps(data))
        checks = gate.inspect()["checks"]
        self.assertEqual(["invalid", "failed", "passed"], [row["status"] for row in checks])

    def test_missing_clock_preserves_runner_exit_codes(self):
        bash = subprocess.check_output(["bash", self.testing / "env.sh", "--bash"], text=True).strip()
        command = 'unset EPOCHREALTIME EPOCHSECONDS SECONDS; source "$@"'
        for args, expected in [(("--help",), 0), (("--suite", "smoke"), 0),
                               (("--quick", "--jobs", "2"), 0), (("--suite", "smoke"), 1)]:
            with self.subTest(args=args, expected=expected):
                if expected:
                    self.rules.write_text("REPOSITORY_QUICK=(smoke)\nrun_suite() { return 7; }\n")
                result = subprocess.run([bash, "-uc", command, "bash", self.testing / "run.sh", *args],
                                        cwd=self.repo, capture_output=True, text=True)
                self.assertEqual(expected, result.returncode, result.stderr)
                self.assertNotIn("unbound variable", result.stderr)

    def test_install_profile_isolated_from_parent_project(self):
        sdd = self.repo / "agent/skills/sdd"
        sdd.mkdir(parents=True)
        manifest = sdd / "manifest.yaml"
        manifest.write_text("kind: skill\nname: sdd\ndistribution: {include: [SKILL.md]}\n")
        (sdd / "SKILL.md").write_text("runtime")
        command = [sys.executable, "-B", "-m", "agent.dev.testing.regression"]
        with patch.dict(os.environ, REPOSITORY_PREFLIGHT="1"):
            plan = subprocess.run(["bash", self.testing / "run.sh", "--full",
                                   "--no-integration", "--print-plan"], cwd=self.repo,
                                  capture_output=True, text=True, check=False)
            self.assertEqual(plan.returncode, 0, plan.stderr)
            self.assertEqual(plan.stdout.strip(), "smoke smoke")
            result = subprocess.run(command + ["--preflight"], cwd=self.repo,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest.write_text("kind: skill\nname: sdd\ndistribution: {dev: [tests]}\n")
            result = subprocess.run(command + ["--preflight"], cwd=self.repo,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("sdd/tests", result.stderr)

    def test_module_preflight_respects_profile_without_running_suites(self):
        command = [sys.executable, "-B", "-m", "agent.dev.testing.regression", "--preflight"]
        self.rules.write_text("REPOSITORY_QUICK=(smoke)\nrun_suite() { touch dispatched; }\n")
        result = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.repo / "dispatched").exists())
        self.assertFalse((self.repo / ".agent-regression").exists())

        # The standard profile must fail closed even if both project markers are gone.
        shutil.copyfile(ROOT / "agent/dev/testing/repository/profiles.sh", self.rules)
        result = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing skill:sdd:sdd", result.stderr)

    def test_preflight_and_ensure_stop_before_dispatch(self):
        from agent.dev.testing.regression import Gate
        runner = self.testing / "run.sh"
        runner.write_text("""if [[ "$*" == --preflight && "$AGENT_REGRESSION_ACTIVE" == 1 ]]; then
    echo 'missing skill:sdd:sdd' >&2
    exit 1
fi
touch dispatched
exit 2
""")
        command = [sys.executable, "-B", "-m", "agent.dev.testing.regression", "--preflight"]
        result = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing skill:sdd:sdd", result.stderr)
        self.assertFalse((self.repo / ".agent-regression").exists())
        with self.assertRaisesRegex(ValueError, "missing skill:sdd:sdd"):
            Gate(self.repo).ensure()
        with patch.dict(os.environ, AGENT_REGRESSION_ACTIVE="1"):
            result = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("递归", result.stderr)
        self.assertFalse((self.repo / "dispatched").exists())

    def test_subtests_require_actual_success_even_when_parent_was_timed(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        source = self.case.read_text().replace("self.assertTrue(True)", """
        for value in range(2):
            with self.subTest(value=value):
                if value < LIMIT:
                    self.skipTest('offline')
                self.assertEqual(value, 1)
""")
        self.case.write_text(source.replace("LIMIT", "2"))
        with self.assertRaisesRegex(ValueError, "integration 输入变化或证据无效"):
            gate.ensure()
        self.case.write_text(source.replace("LIMIT", "1"))
        gate.recheck(gate.ensure())

    def test_full_without_process_records_needs_a_real_pass(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        for blocked, mixed in (
            ("Ran 2 tests in 0.01s\nOK (skipped=2)", "Ran 2 tests in 0.01s\nOK (skipped=1)"),
            (".F  [100%]", ".s  [100%]\n1 passed, 1 skipped in 0.1s"),
            ("s   [100%]", "s  [ 50%]\n.  [100%]"),
            ("==== 2 skipped in 0.01s ====", "==== 1 skipped, 1 passed in 0.01s ===="),
            ("总计: 2, 通过: 0, 失败: 0, 跳过: 2", "总计: 2, 通过: 1, 失败: 0, 跳过: 1"),
        ):
            with self.subTest(blocked=blocked):
                def emit(log):
                    self.rules.write_text("REPOSITORY_QUICK=(smoke)\nrun_suite() { echo '" + log + "'; }\n")

                emit(blocked)
                with self.assertRaisesRegex(ValueError, "full 输入变化或证据无效"):
                    gate.ensure()
                emit(mixed)
                state = gate.ensure()
                gate.recheck(state)
                report = json.loads((gate.root / state["round_id"] / "full/report.json").read_text())
                self.assertEqual(report["results"][0]["details"]["cases"], 2)

    def test_full_separate_plan_is_complete(self):
        batch = self.repo / ".results"
        subprocess.run(["bash", self.testing / "run.sh", "--full", "--no-integration",
                        "--results-dir", batch], cwd=self.repo, check=True)
        report = json.loads((batch / "report.json").read_text())
        self.assertEqual(report["planned_identities"], ["smoke"])
        self.assertTrue(report["complete"])

    def test_runner_marks_standalone_suites_non_recursive(self):
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { test "$AGENT_REGRESSION_ACTIVE" = 1; }\n')
        subprocess.run(["bash", self.testing / "run.sh", "--full", "--no-integration"],
                       cwd=self.repo, check=True)

    def test_measurement_write_failure_does_not_change_evidence(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        gate.root.mkdir()
        target = self.repo.parent / "outside"
        target.mkdir()
        (gate.root / "measurements").symlink_to(target)
        with self.assertLogs(level="WARNING") as warnings:
            first = gate.ensure()
        self.assertIn("计时未知", str(warnings.output))
        gate.recheck(first)
        self.assertTrue(first["ready"])
        self.assertFalse(list(target.iterdir()))

    def test_broken_diagnostics_preserve_gate_decisions(self):
        (self.testing / "measurement.py").write_text("raise OSError('offline')\n")
        command = [sys.executable, "-B", "-m", "agent.dev.testing.regression"]
        for fail in (False, True):
            if fail:
                self.case.write_text(self.case.read_text().replace("True)", "False)"))
            result = subprocess.run(command, cwd=self.repo, capture_output=True, text=True)
            self.assertIn("计时未知", result.stderr)
            if fail:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("integration 回归失败", result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(json.loads(result.stdout)["ready"])

    def test_reuse_and_repair_only_missing_evidence(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        self.assertFalse(gate.preview()["ready"])
        self.assertFalse(gate.root.exists())
        first = gate.ensure()
        self.assertEqual(Gate(self.repo).ensure(), first)
        batch = gate.root / first["round_id"]
        full = batch / "full/report.json"
        before = full.stat().st_mtime_ns
        (batch / "integration/suite.1").write_text("fake success")
        with self.assertRaises(ValueError):
            gate.recheck(first)
        self.assertFalse(gate.preview()["ready"])
        repaired = gate.ensure()
        self.assertEqual(repaired["round_id"], first["round_id"])
        self.assertEqual(full.stat().st_mtime_ns, before)
        gate.recheck(repaired)
        logs = gate.root / "measurements"
        suites = [json.loads(path.read_text()) for path in logs.glob("suite-*.json")]
        self.assertEqual(len(suites), 3)
        self.assertTrue(any(row["slowest_ms"] for row in suites))
        rounds = [json.loads(path.read_text()) for path in logs.glob("round-*.json")]
        self.assertCountEqual([sorted((kind, label) for kind, label, *_ in row["events"]
                                     if kind != "wait") for row in rounds], [
            [("execute", "full"), ("execute", "integration")],
            [("reuse", "full"), ("reuse", "integration")],
            [("retry", "integration"), ("reuse", "full")],
        ])
        self.assertTrue(all(row["wait"] is not None for row in rounds))
        self.case.write_text(self.case.read_text() + "# dirty")
        with self.assertRaises(ValueError):
            gate.recheck(repaired)
        second = gate.ensure()
        self.assertNotEqual(second["round_id"], first["round_id"])
        with patch.dict(os.environ, LANG="C"):
            self.assertFalse(gate.preview()["ready"])
        self.rules.write_text(self.rules.read_text() + "# new rule")
        self.assertFalse(gate.preview()["ready"])

    def demo_home(self):
        home = self.repo.parent / "home"
        home.mkdir()
        skill = self.repo / "agent/skills/demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: demo\n---\nhello")
        (skill / "manifest.yaml").write_text(json.dumps(dict(
            schema=2, kind="skill", name="demo", version="2026.1228.1",
            contract="1.0.0", exports={"entry": "SKILL.md"},
            distribution={"include": ["manifest.yaml", "SKILL.md"]})))
        return home

    def delivery_fixture(self):
        home = self.demo_home()
        record = self.repo.parent / "record.json"
        record.write_text(json.dumps(dict(version="2026.1228.1", roots={"skill:demo": None},
                                          acceptance="agent/dev/test_combo.py")))
        (self.repo / "agent/dev/test_combo.py").write_text(
            'import unittest\nfrom pathlib import Path\nclass Check(unittest.TestCase):\n'
            '    def test_entry(self): self.assertIn("hello", '
            '(Path.home()/".agents/skills/demo/SKILL.md").read_text())\n')
        origin = self.repo.parent / "official"
        origin.mkdir()
        output = origin / "releases"

        def commit(root):
            subprocess.run(["git", "-C", root, "add", "."], check=True)
            subprocess.run(["git", "-C", root, "-c", "user.name=Fixture",
                            "-c", "user.email=test@example.org", "commit", "-qm", "fixture"], check=True)

        for root in (self.repo, origin):
            subprocess.run(["git", "-C", root, "init", "-q"], check=True)
            (root / ".gitignore").write_text(".agent-regression/\n")
        commit(origin)

        def run(action, publish=False, *args):
            if publish:
                script = ROOT / "agent/skills/agent-publish/scripts/publish.py"
                options = ["--record", record, "--output", output]
            else:
                script = ROOT / "agent/skills/agent-install/scripts/install.py"
                options = ["--home", home, "--packages", "demo"]
            return subprocess.run([sys.executable, "-IB", script, action, "--meta",
                                   self.repo, *options, *args], text=True, capture_output=True,
                                  env=dict(os.environ, AGENT_OFFICIAL_GIT=str(origin)))

        def preview(publish=False):
            result = run("preview", publish)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        return home, output, commit, run, preview

    def test_release_then_install_reuses_round(self):
        home, _, commit, run, preview = self.delivery_fixture()
        runner = self.testing / "run.sh"
        trace = self.repo.parent / "commands"
        runner.write_text('if [[ " $* " != *" --print-plan "* ]]; then echo "${@:1:2}" >> ../commands; fi\n'
                          + runner.read_text())
        commit(self.repo)
        cmd = [sys.executable, "-B", "-m", "agent.dev.testing.regression", "--inspect",
               "--target", "release"]
        candidate = json.loads(subprocess.check_output(cmd, cwd=self.repo))
        self.assertFalse(trace.exists())
        result = run("apply", True, "--approve", preview(True)["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)["evidence"]
        self.assertEqual(candidate["baseline"], evidence["baseline"])
        self.assertCountEqual(["--preflight", "--full --no-integration", "--suite integration"],
                              trace.read_text().splitlines())

        added = json.loads(subprocess.check_output(cmd + ["--target", "source-install"], cwd=self.repo))
        self.assertEqual(["reuse", "reuse"], [c["source"] for c in added["checks"][:2]])
        plan = preview()
        self.assertNotEqual(run("apply").returncode, 0)
        self.assertFalse(list(home.iterdir()))
        result = run("apply", False, "--approve", plan["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        installed = json.loads(result.stdout)["regression"]
        for key in ("round_id", "baseline", "full", "integration"):
            self.assertEqual(evidence[key], installed[key])
        self.assertEqual(plan["regression"], installed)
        self.assertEqual("hello", (home / ".agents/skills/demo/SKILL.md").read_text().splitlines()[-1])
        after = preview()
        self.assertEqual(str(home.resolve()), after["target"])
        self.assertEqual(plan["lock"], after["lock"])
        self.assertFalse(after["conflicts"])
        self.assertEqual(["--preflight"], trace.read_text().splitlines()[3:])

        other = self.repo.parent / "other"
        subprocess.run(["git", "clone", "-q", self.repo, other], check=True)
        fresh = json.loads(subprocess.check_output(cmd + ["--target", "source-install"], cwd=other))
        self.assertTrue(candidate["candidate"]["clean_commit"])
        self.assertEqual(candidate["candidate"]["clean_commit"], fresh["candidate"]["clean_commit"])
        self.assertNotEqual(installed["baseline"], fresh["baseline"])
        self.assertFalse(fresh["ready"])
        self.assertEqual(["full", "integration"], fresh["missing"])

    def test_install_and_publish_block_failure_and_share_success(self):
        home, output, commit, run, preview = self.delivery_fixture()
        ok = self.case.read_text()
        self.case.write_text(ok.replace("(True)", "(False)"))
        commit(self.repo)
        old = preview()
        self.assertFalse(old["regression"]["ready"])
        self.assertFalse((self.repo / ".agent-regression").exists())
        for publish in (False, True):
            plan = preview(publish)
            result = run("apply", publish, "--approve", plan["approval"])
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("integration 回归失败", result.stderr)
            self.assertFalse(output.exists())
            self.assertFalse(list(home.iterdir()))
        self.case.write_text(ok.replace("self.assertTrue(True)", "self.skipTest('offline')"))
        commit(self.repo)
        for publish in (False, True):
            with self.subTest(publish=publish):
                plan = preview(publish)
                result = run("apply", publish, "--approve", plan["approval"])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("integration 输入变化或证据无效", result.stderr)
                self.assertFalse(output.exists())
                self.assertFalse(list(home.iterdir()))
        ci = subprocess.run([sys.executable, "-B", "-m", "agent.dev.testing.regression"],
                            cwd=self.repo, text=True, capture_output=True)
        self.assertNotEqual(ci.returncode, 0)
        self.assertIn("integration 输入变化或证据无效", ci.stderr)
        self.case.write_text(ok + "    def test_optional(self): self.skipTest('offline')\n")
        commit(self.repo)
        self.assertNotEqual(run("apply", False, "--approve", old["approval"]).returncode, 0)
        result = run("apply", False, "--approve", preview()["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((home / ".agents/skills/demo/SKILL.md").is_file())
        self.assertFalse((home / ".agents/dev").exists())
        release = preview(True)
        self.assertTrue(release["regression"]["ready"])
        result = run("apply", True, "--approve", release["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((output / "2026.1228.1/plan.json").is_file())
        self.assertEqual(preview()["regression"], release["regression"])

    def test_mixed_round_and_recursive_execution_fail_closed(self):
        from agent.dev.testing.regression import Gate
        gate = Gate(self.repo)
        state = gate.ensure()
        receipt = gate.root / "current.json"
        before = receipt.read_bytes()
        with patch.dict(os.environ, AGENT_REGRESSION_ACTIVE="1"):
            with self.assertRaisesRegex(ValueError, "递归"):
                gate.ensure()
        self.assertEqual(receipt.read_bytes(), before)
        report = gate.root / state["round_id"] / "integration/report.json"
        other = json.loads(report.read_text())
        other["round_id"] = "foreign"
        report.write_text(json.dumps(other))
        self.assertEqual(gate.preview()["missing"], ["integration"])

    def test_inputs_change_during_collection_stops_before_integration(self):
        from agent.dev.testing.regression import Gate
        self.rules.write_text("REPOSITORY_QUICK=(smoke)\nrun_suite() { echo OK; touch dirty; }\n")
        gate = Gate(self.repo)
        with self.assertRaisesRegex(ValueError, "变化"):
            gate.ensure()
        self.assertFalse(list(gate.root.glob("*/integration")))
        self.assertFalse(gate.preview()["ready"])

    def test_locked_recheck_never_replaces_invalid_evidence(self):
        script = ROOT / "agent/skills/agent-install/scripts/install.py"
        main = runpy.run_path(str(script))["main"]
        from modules.core.foundation.common.filesystem import transaction
        from dev.testing.regression import Gate
        home = self.demo_home()
        counter = self.repo.parent / "planned"
        self.rules.write_text(self.rules.read_text() + 'echo plan >> "$ROOT/../planned"\n')
        gate = Gate(self.repo)
        evidence = gate.ensure()
        log = gate.root / evidence["round_id"] / "integration/suite.1"
        exclusive = transaction.exclusive

        @contextmanager
        def interrupt(root):
            with exclusive(root):
                before = counter.read_bytes()
                log.write_text("changed under lock")
                try:
                    yield
                finally:
                    self.assertEqual(counter.read_bytes(), before)

        args = ["--meta", str(self.repo), "--home", str(home), "--packages", "demo"]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["preview", *args]), 0)
        approval = json.loads(out.getvalue())["approval"]
        with patch.object(transaction, "exclusive", interrupt), redirect_stderr(io.StringIO()) as err:
            self.assertNotEqual(main(["apply", *args, "--approve", approval]), 0)
        self.assertIn("证据已变化", err.getvalue())
        self.assertEqual(log.read_text(), "changed under lock")
        self.assertFalse(list(home.iterdir()))
