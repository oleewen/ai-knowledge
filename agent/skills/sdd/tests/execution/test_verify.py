"""Isolated candidate checks through the verify operation."""
import subprocess
import tempfile
import unittest
from pathlib import Path


class Verify(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.root = Path(tree.name).resolve()
        self.git("init", "-q")
        self.a, self.d, self.e = [self.commit(name) for name in ("start", "one", "two")]
        self.data = dict(candidate=self.e, base=self.a, targets=["development"],
                         scope={"first": "01", "second": "02"},
                         integrated={"01": self.d, "02": self.e},
                         reviews={"high": "passed", "regular": "pending"},
                         blockers=[], budget=3, busy=1, inputs="tools-v1", required=[])

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.root, *args], text=True).strip()

    def commit(self, name):
        (self.root / name).write_text(name)
        self.git("add", name)
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org",
                 "commit", "-qm", name)
        return self.git("rev-parse", "HEAD")

    def verify(self, **changes):
        from scripts.lib.verify import verify
        return verify(self.root, {**self.data, **changes})

    def test_scope_and_candidate_before_preflight(self):
        for changes in (dict(scope={"first": "01", "second": None}),
                        dict(integrated={"01": self.d}), dict(candidate=self.d),
                        dict(blockers=["open"]), dict(busy=3), dict(targets=[])):
            with self.subTest(changes=changes):
                result = self.verify(**changes)
                self.assertFalse(result["ok"])
                self.assertEqual(result["phase"], "blocked")
        (self.root / "two").write_text("drift")
        self.assertFalse(self.verify()["ok"])

    def test_missing_entry_keeps_manual_plan_and_total_range(self):
        result = self.verify(plan=["pytest", "lint"], required=["smoke"])
        self.assertEqual(result["total"], ["one", "two"])
        self.assertEqual(result["delta"], result["total"])
        self.assertEqual(result["pending"], ["pytest", "lint", "smoke"])
        self.assertFalse(result["ok"])
        self.assertIn("全量", self.verify(base=None)["warnings"][0])

    def project(self):
        testing = self.root / "agent/dev/testing"
        testing.mkdir(parents=True)
        (testing / "run.sh").write_text('echo "$@ jobs=$AGENT_RELEASE_JOBS" >> .git/runs\n')
        (testing / "regression.py").write_text("""
import json
from pathlib import Path

class Gate:
    def __init__(self, root):
        self.root = root

    def preflight(self, base):
        Path(".git/preflight").write_text(str(base))

    def inspect(self, *, targets, required, base):
        checks = [dict(identity="case", suite="full", status="missing",
                       required_by=["development", "affected"])]
        return dict(scope=targets, baseline="snapshot", inputs={"tools":"v1"},
                    ready=False, missing=["full", "integration"], changes=["missing"],
                    checks=checks, round_id="")
""")
        self.git("add", "agent")
        self.data["candidate"] = self.commit("project")
        return self.root / ".git/runs"

    def test_ticket_and_development_dispatch_only_selected_checks(self):
        import shutil
        from scripts.lib import landing_host
        try:
            from agent.dev.testing.tests.test_regression import TinyCheckout
        except ModuleNotFoundError as exc:
            if exc.name != "agent":
                raise
            self.skipTest("需在 PYTHONPATH 提供工程入口")
        TinyCheckout.setUp(self)
        with self.rules.open("a") as stream:
            stream.write('echo "$@" >> "$ROOT/.git/dispatch"\n')
        shutil.copytree(self.repo / "agent", self.root / "agent",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
        module = self.root / "agent/modules/demo"
        tests = module / "tests"
        tests.mkdir(parents=True)
        (module / "manifest.yaml").write_text("kind: module\nname: demo\n")
        (tests / "suites.yaml").write_text("suites: [{id: demo, runner: unittest, path: .}]\n")
        shutil.copy(self.case, tests)
        self.git("add", "agent")
        base = self.commit("origin")
        (module / "change.py").touch()
        self.git("add", "agent")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "change")
        head = self.git("rev-parse", "HEAD")
        trace = self.root / ".git/dispatch"

        def dispatched():
            return [line.split()[0] for line in trace.read_text().splitlines()
                    if line.startswith(("--affected ", "--preflight")) and "--print-plan" not in line]

        self.assertTrue(landing_host.preflight(self.root, base))
        self.assertEqual(["--affected"], dispatched())
        result = self.verify(candidate=head, base=base)
        self.assertTrue(result["ok"], result)
        self.assertFalse(result["regression_ready"])
        self.assertEqual(["--affected", "--affected"], dispatched())
        expected = ["Gate.ticket_preflight", "base=" + base, "require_partial=True"]
        self.assertIn(expected, result["executed"])
        self.assertTrue(any(row["command"] == expected for row in result["checks"]))
        self.assertTrue(landing_host.preflight(self.root, self.a))
        self.assertEqual(["--affected", "--affected", "--preflight"], dispatched())

        (tests / self.case.name).write_text("raise AssertionError('selected consumer')\n")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qam", "broken")
        with self.assertRaisesRegex(ValueError, "demo"):
            landing_host.preflight(self.root, base)
        failed = self.verify(candidate=self.git("rev-parse", "HEAD"), base=base)
        self.assertFalse(failed["ok"])
        self.assertIn(expected, failed["executed"])
        self.assertTrue(any(row["command"] == expected and row["status"] == "failed"
                            for row in failed["checks"]))

    def test_review_before_execution_and_delta_after_valid_result(self):
        runs = self.project()
        early = self.verify(reviews={"high": "pending", "regular": "passed"})
        self.assertEqual(early["phase"], "preflight")
        self.assertFalse(runs.exists())
        self.assertEqual((self.root / ".git/preflight").read_text(), self.a)
        first = self.verify()
        self.assertTrue(first["ok"], first)
        self.assertFalse(first["accepted"])
        self.assertIn(f"--affected-base {self.a} jobs=2", runs.read_text())
        later = self.commit("fix")
        retry = self.verify(history=[first], candidate=later, busy=2)
        self.assertTrue(retry["ok"], retry)
        self.assertEqual(retry["delta"], ["fix"])
        self.assertIn("one", retry["total"])
        self.assertIn(f"--affected-base {first['candidate']} jobs=1", runs.read_text())
        drift = self.verify(history=[first], candidate=later, inputs="tools-v2")
        self.assertEqual(drift["delta"], drift["total"])

    def test_full_round_repair_reuse_and_independent_obligations(self):
        runs = self.project()
        module = self.root / "agent/dev/testing/regression.py"
        with module.open("a") as f:
            f.write("""
    def inspect(self, *, targets, required, base):
        mode = Path(".git/mode").read_text()
        missing = [] if mode == "ready" else ["integration"]
        checks = [dict(identity=s, suite=s, status="missing" if s in missing else "passed",
                       source="reuse", digest="digest", required_by=targets) for s in ("full", "integration")]
        for target, item in (("release", "install"), ("source-install", "install-approval")):
            if target in targets:
                checks.append(dict(identity=item, suite=target, status="planned", command=[]))
        for name in required:
            checks.append(dict(identity=name, suite="targeted", status="planned",
                               command=["bash","agent/dev/testing/run.sh","--suite",name]))
        return dict(scope=targets, baseline="snapshot", inputs={"tools":"v1"},
                    ready=not missing, missing=missing, changes=["round"] if mode=="mixed" else [],
                    full="digest", integration="digest" if not missing else "",
                    checks=checks, round_id="a"*32)

    def ensure(self, baseline, **options):
        assert baseline == "snapshot"
        Path(".git/runs").write_text("repair integration\\n")
        Path(".git/mode").write_text("ready")
        return self.inspect(**options)
""")
        self.git("add", "agent")
        self.data.update(candidate=self.commit("full"), targets=["regression"])
        mode = self.root / ".git/mode"
        mode.write_text("mixed")
        self.assertFalse(self.verify()["ok"])
        self.assertFalse(runs.exists())
        mode.write_text("partial")
        repaired = self.verify()
        self.assertTrue(repaired["ok"], repaired)
        self.assertEqual(runs.read_text(), "repair integration\n")
        added = self.verify(targets=["release", "source-install"], busy=2, required=["extra"])
        self.assertFalse(added["ok"])
        self.assertTrue(added["regression_ready"])
        self.assertEqual(added["pending"], ["install", "install-approval"])
        self.assertEqual(runs.read_text(), "repair integration\n--suite extra jobs=1\n")

    def test_repaired_report_cannot_change_before_final_check(self):
        self.project()
        module = self.root / "agent/dev/testing/regression.py"
        with module.open("a") as f:
            f.write("""
    def inspect(self, **options):
        return self.report(options, "reuse", "changed", Path(".git/done").exists())

    def ensure(self, baseline, **options):
        Path(".git/done").touch()
        return self.report(options, "execute", "original", True)

    def report(self, options, source, digest, ready):
        checks = [dict(identity=s, suite=s, status="passed" if ready else "missing",
                       source=source, digest=digest) for s in ("full", "integration")]
        return dict(scope=options["targets"], baseline="snapshot", inputs={}, ready=ready,
                    missing=[] if ready else ["full", "integration"], changes=[], checks=checks,
                    round_id="a"*32, full=digest, integration=digest)
""")
        self.git("add", "agent")
        result = self.verify(candidate=self.commit("changed"), targets=["regression"])
        self.assertFalse(result["ok"], result)

    def test_operation_requires_explicit_candidate_and_targets(self):
        import argparse
        from scripts.lib.verify import register

        parser = argparse.ArgumentParser()
        register(parser.add_subparsers())
        args = parser.parse_args(["verify", "spec-one", "--candidate", self.e, "--target", "development",
                                  "--target", "release"])
        self.assertEqual(args.candidate, self.e)
        self.assertEqual(args.targets, ["development", "release"])

    def test_project_required_and_targeted_outside_affected(self):
        runs = self.project()
        module = self.root / "agent/dev/testing/regression.py"
        module.write_text(module.read_text().replace(
            'return dict(scope=targets',
            '''checks.extend(dict(identity=i, suite="full", status="missing", required_by=[reason])
                      for i, reason in [("lint", "project"), ("pkg:extra", "targeted")])
        return dict(scope=targets'''))
        self.git("add", "agent")
        result = self.verify(candidate=self.commit("mandatory"), required=["pkg:extra"])
        self.assertTrue(result["ok"], result)
        self.assertIn("--suite lint jobs=2", runs.read_text())
        self.assertIn("--suite pkg:extra jobs=2", runs.read_text())

    def test_incomplete_history_cannot_shrink_coverage(self):
        self.project()
        first = self.verify()
        self.assertTrue(first["ok"], first)
        later = self.commit("fix")
        incomplete = dict(first, checks=[])
        result = self.verify(candidate=later, history=[incomplete])
        self.assertEqual(result["delta"], result["total"])
        self.assertFalse(self.verify(candidate=later, required=["omitted"])["ok"])

    def test_explicit_deferral_needs_evidence_and_review_is_candidate_bound(self):
        runs = self.project()
        scope = {"first": "01", "second": "02", "later": {"deferred": "decision-3"}}
        result = self.verify(scope=scope, reviews=dict(self.data["reviews"], candidate=self.d))
        self.assertFalse(result["ok"])
        self.assertFalse(runs.exists())
        result = self.verify(scope=scope)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["scope"], scope)

    def test_partial_verification_rejects_unconfirmed_coverage(self):
        import json
        runs = self.project()
        module = self.root / "agent/dev/testing/regression.py"
        module.write_text(module.read_text().replace("ready=False", "partial=True, ready=False") + """
    def ticket_preflight(self, base, require_partial):
        assert require_partial is True
        return json.loads(Path(".git/result").read_text())
""")
        self.git("add", "agent")
        head = self.commit("partial")
        for value in (None, "unknown", "full", False, "affected"):
            with self.subTest(value=value):
                (self.root / ".git/result").write_text(json.dumps(value))
                result = self.verify(candidate=head)
                self.assertEqual(value == "affected", result["ok"], result)
                row, = result["checks"]
                self.assertEqual("passed" if value == "affected" else "failed", row["status"])
                self.assertEqual(["Gate.ticket_preflight", "base=" + self.a, "require_partial=True"],
                                 row["command"])
                self.assertEqual([row["command"]], result["executed"])
                self.assertFalse(runs.exists())

    def test_failed_check_keeps_command_and_blocks_reuse(self):
        self.project()
        runner = self.root / "agent/dev/testing/run.sh"
        runner.write_text("echo failed >&2\nexit 1\n")
        self.git("add", "agent")
        failure = self.verify(candidate=self.commit("failed"))
        self.assertFalse(failure["ok"])
        self.assertEqual(failure["checks"][0]["status"], "failed")
        self.assertEqual(failure["checks"][0]["command"][-1], self.a)
        self.assertIn("failed", failure["gaps"][0])

    def test_development_rechecks_reused_receipt(self):
        runs = self.project()
        module = self.root / "agent/dev/testing/regression.py"
        with module.open("a") as f:
            f.write("""
    def inspect(self, *, targets, required, base):
        receipt = Path(".git/receipt")
        round_id, digest, *changes = receipt.read_text().split()
        receipt.write_text(Path(".git/next").read_text())
        checks = [dict(identity="case", suite="full", status="passed", source="reuse",
                       required_by=["affected"], digest=digest)]
        return dict(scope=targets, baseline="snapshot", inputs={"tools":"v1"},
                    ready=True, missing=[], changes=changes, full=digest, integration="f"*64,
                    checks=checks, round_id=round_id)
""")
        self.git("add", "agent")
        self.data["candidate"] = self.commit("reuse")
        for batch, digest, change in [("b", "d", ""), ("b", "c", ""), ("a", "d", ""),
                                      ("a", "c", "round"), ("a", "c", "")]:
            with self.subTest(batch=batch, digest=digest, change=change):
                (self.root / ".git/receipt").write_text("a"*32 + " " + "c"*64)
                (self.root / ".git/next").write_text(batch*32 + " " + digest*64 + " " + change)
                result = self.verify()
                if change:
                    self.assertFalse(result["ok"], result)
                    self.assertIn("拒绝混轮回执", result["gaps"])
                elif (batch, digest) == ("a", "c"):
                    self.assertTrue(result["ok"], result)
                else:
                    self.assertFalse(result["ok"], result)
                    self.assertIn("复用证据已失效", result["gaps"])
        self.assertFalse(runs.exists())


class VerifyCommand(unittest.TestCase):
    from execution.test_startup import Startup as Fixture
    call, request, apply = Fixture.call, Fixture.request, Fixture.apply
    git, start, invoke = Fixture.git, Fixture.start, Fixture.invoke

    def setUp(self):
        self.Fixture.setUp(self)
        self.project = Verify()
        self.project.root = self.main
        self.project.data = {}

    def prepare_candidate(self):
        import os
        from unittest.mock import patch
        from execution.test_integration import Serial
        from scripts.lib import integration
        from scripts.lib.ownership import dispatch

        self.project.git("add", "agent")
        self.base = self.prepare[7] = self.project.commit("origin")
        self.apply(self.prepare)
        self.apply(self.start(self.main))
        self.head = self.project.commit("01")
        Serial.implement(self, "01", self.ticket)
        with patch.dict(os.environ, SDD_TOKEN=self.token), patch.object(
                integration, "SERIAL_POLICY", Serial.review.__get__(self)):
            self.assertEqual(dispatch(self.args)["status"], "integrated")
        return dict(run="r", workspace=str(self.main), base=self.head,
                    scope={"first": "01"}, integrated={"01": self.head},
                    reviews={"high": "passed", "regular": "pending"}, blockers=[],
                    budget=2, busy=1, inputs="tools", required=[])

    def test_preview_and_approved_execution_use_prepared_origin(self):
        runs = self.project.project()
        data = self.prepare_candidate()
        options = ["--candidate", self.head, "--target", "development"]
        plan = self.request("verify", data, *options)
        self.assertEqual(plan["phase"], "preflight", plan)
        self.assertFalse(runs.exists())
        data.update(revision=plan["revision"], host_confirmed=True)
        self.request("verify", data, *options, "--apply", fail=True)
        data.update(authorized=True)
        for change in (dict(inputs="drift"), dict(integrated={"01": self.base}),
                       dict(host_confirmed=1), dict(authorized="yes")):
            self.request("verify", dict(data, **change), *options, "--apply", fail=True)
        pending = dict(data, reviews={"high": "pending", "regular": "passed"})
        preview = self.request("verify", pending, *options, fail=True)
        self.assertEqual(preview["phase"], "preflight")
        pending["revision"] = preview["revision"]
        self.request("verify", pending, *options, "--apply", fail=True)
        self.assertFalse(runs.exists())
        result = self.request("verify", data, *options, "--apply")
        self.assertEqual(result["phase"], "verified")
        self.assertEqual(result["total"], ["01"])
        self.assertIn("--affected-base " + self.base, runs.read_text())

    def test_real_round_reuse_and_mixed_report(self):
        import json
        import shutil
        try:
            from agent.dev.testing.tests.test_regression import TinyCheckout
            from agent.dev.testing.regression import Gate
        except ModuleNotFoundError as exc:
            if exc.name != "agent":
                raise
            self.skipTest("需在 PYTHONPATH 提供 R02 工程入口")
        if not hasattr(Gate, "inspect"):
            self.skipTest("工程入口尚未包含 R02")
        TinyCheckout.setUp(self)
        shutil.copytree(self.repo / "agent", self.main / "agent")
        data = self.prepare_candidate()
        data.update(target="regression", candidate=self.head)
        preview = self.request("verify", data)
        folder = self.main / ".agent-regression"
        self.assertFalse(folder.exists())
        data.update(authorized=True, host_confirmed=True, revision=preview["revision"])
        first = self.request("verify", data, "--apply")
        self.assertTrue(first["regression_ready"])
        data["budget"] += 1
        data["revision"] = self.request("verify", data)["revision"]
        second = self.request("verify", data, "--apply")
        self.assertEqual(first["round_id"], second["round_id"])
        self.assertEqual([c["source"] for c in second["checks"]], ["reuse", "reuse"])
        report = folder / first["round_id"] / "integration/report.json"
        report.write_text(report.read_text() + "\n")
        data["revision"] = self.request("verify", data)["revision"]
        repaired = self.request("verify", data, "--apply")
        self.assertEqual(first["round_id"], repaired["round_id"])
        self.assertEqual([c["source"] for c in repaired["checks"]], ["reuse", "execute"])
        report.write_text(json.dumps(dict(json.loads(report.read_text()), round_id="f"*32)))
        data["revision"] = self.request("verify", data)["revision"]
        failed = self.request("verify", data, "--apply", fail=True)
        self.assertIn("拒绝混轮回执", failed["blockers"])
