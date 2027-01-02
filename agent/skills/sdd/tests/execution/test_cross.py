"""Exercise the opt-in integration host against disposable linked worktrees."""
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from execution import test_integration
from scripts.lib import integration
from scripts.lib.ownership import dispatch


class Cross(unittest.TestCase):
    setUp = test_integration.Serial.setUp
    ticket = test_integration.Serial.ticket
    invoke = test_integration.Serial.invoke
    call = test_integration.Serial.call
    git = test_integration.Serial.git
    claim = test_integration.Serial.claim
    commit = test_integration.Serial.commit
    implement = test_integration.Serial.implement

    def prepare(self):
        test_integration.Serial.prepare(self)
        self.source, self.trial = self.root / "source", self.root / "trial"
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("switch", "-qc", "main", self.base)
        self.git("worktree", "add", "-q", self.source, "serial")
        self.git("worktree", "add", "-qb", "trial", self.trial)
        self.args.expected_head = self.base
        self.runs = []
        self.host = dict(source=self.source, trial=self.trial, branch="trial", target="main",
                         review=self.review, sync={})
        self.enterContext(patch.object(integration, "CROSS_POLICY", lambda key: self.host,
                                       create=True))

    def review(self, landing):
        phase = landing["phase"]
        return dict(claim=landing["claim"], diff=landing["diff"], commits=landing["commits"],
                    trace=landing["trace"], scope="01 only", handback="returned", checks=[
            dict(command="local", inputs="v1", coverage="contract", dependencies="v1",
                 environment="local", formal=False, reuse=True,
                 run=lambda: self.runs.append(phase) is None)])

    def test_same_candidate_and_equivalent_receipt(self):
        self.prepare()
        self.assertEqual(dispatch(self.args)["status"], "integrated")
        candidate = self.git("-C", self.trial, "rev-parse", "HEAD")
        self.assertEqual(self.git("rev-parse", "HEAD"), candidate)
        self.assertEqual(self.git("show", "-s", "--format=%P"), f"{self.base} {self.head}")
        self.assertEqual(self.runs, ["trial"])
        status = self.call("status", self.feature)
        self.assertEqual(status["ready"], ["02", "03"])
        self.assertEqual(status["acceptance"], "pending")

    def test_sync(self):
        self.prepare()
        self.sync()
        self.assertEqual(dispatch(self.args)["status"], "integrated")
        record = self.record()
        self.assertEqual(record["paths"], ["01"])
        self.assertEqual(record["trace"][1]["source"], self.args.expected_head)
        self.assertEqual(record["trace"][1]["paths"], [])
        self.assertEqual(record["trace"][0]["paths"], ["01"])

    def record(self):
        line = next(x for x in self.path.read_text().splitlines() if x.startswith(integration.PREFIX))
        return json.loads(line[len(integration.PREFIX):])

    def sync(self, edit=False):
        before = self.head
        self.commit("peer")
        self.args.expected_head = self.head
        self.git("-C", self.trial, "merge", "--ff-only", self.head)
        self.git("-C", self.source, "merge", "--no-commit", "--no-ff", self.head)
        if edit:
            (self.source / "peer").write_text("extra")
        self.git("-C", self.source, "commit", "-qam", "sync")
        self.args.commit = self.git("-C", self.source, "rev-parse", "HEAD")
        self.host["sync"][self.args.commit] = dict(before=before, source=self.head,
                                                   authorization="approved peer")

    def test_resume(self):
        self.prepare()
        def formal(landing):
            data = self.review(landing)
            check, = data["checks"]
            if landing["phase"] == "landed":
                check.update(environment="production", run=lambda: False)
            return data

        self.host["review"] = formal
        with self.assertRaisesRegex(ValueError, "落地检查失败"):
            dispatch(self.args)
        m = self.git("rev-parse", "HEAD")
        self.assertNotEqual(m, self.base)
        self.assertEqual(self.call("status", self.feature)["ready"], [])
        self.host["review"] = self.review
        self.assertEqual(dispatch(self.args)["status"], "integrated")
        self.assertEqual(self.git("rev-parse", "HEAD"), m)
        self.assertEqual(self.runs, ["trial", "landed"])

    def check_failure_report(self, stdout, stderr, expected, *, cmd=("checker",), saved=None):
        self.prepare()
        error = subprocess.CalledProcessError(7, cmd, output=stdout, stderr=stderr)

        def fail():
            raise error

        def review(landing):
            data = self.review(landing)
            data["checks"][0]["run"] = fail
            return data

        self.host["review"] = review
        with self.assertRaisesRegex(ValueError, "试合并失败") as caught:
            dispatch(self.args)
        self.assertIs(caught.exception.__cause__, error)
        report = json.loads(next(self.feature.glob(".sdd-failure-*")).read_bytes())
        self.assertEqual(report["command"], ["checker"] if saved is None else saved)
        self.assertEqual(report["output"], expected or str(error))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_checker_path_and_bytes(self):
        self.check_failure_report(None, None, None, cmd=[Path("bin/check"), b"--strict"],
                                  saved=["bin/check", "--strict"])

    def test_checker_bytes_command(self):
        self.check_failure_report(None, None, None, cmd=b"checker", saved="checker")

    def test_checker_without_capture(self):
        self.check_failure_report(None, None, None)

    def test_checker_text_output(self):
        self.check_failure_report("检查", None, "检查")

    def test_checker_stderr_only(self):
        self.check_failure_report(None, b"failed", "failed")

    def test_conflict(self):
        self.prepare()
        (self.repo / "01").write_text("peer")
        self.git("add", "01")
        self.git("commit", "-qm", "peer")
        h = self.args.expected_head = self.git("rev-parse", "HEAD")
        self.git("-C", self.trial, "merge", "--ff-only", h)
        with self.assertRaisesRegex(ValueError, "试合并失败"):
            dispatch(self.args)
        report = json.loads(next(self.feature.glob(".sdd-failure-*")).read_bytes())
        self.assertIn("01", report["conflicts"])
        self.assertIn("CONFLICT", report["output"])
        self.assertEqual(report["expected"], h)
        self.assertEqual(self.git("rev-parse", "HEAD"), h)
        self.assertTrue(self.git("-C", self.trial, "ls-files", "-u"))

    def test_revoked_sync(self):
        self.prepare()
        self.sync()
        def revoke(landing):
            data = self.review(landing)
            data["checks"][0]["run"] = lambda: self.host["sync"].clear() is None
            return data
        self.host["review"] = revoke
        with self.assertRaisesRegex(ValueError, "授权"):
            dispatch(self.args)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.args.expected_head)

    def test_changed_sync_and_missing_proof(self):
        self.prepare()
        self.sync(edit=True)
        with self.assertRaisesRegex(ValueError, "额外编辑"):
            dispatch(self.args)
        self.host["sync"].clear()
        with self.assertRaisesRegex(ValueError, "同步来源"):
            dispatch(self.args)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.args.expected_head)

    def test_lock_and_unknown_write(self):
        from scripts.lib.ownership import locked
        self.prepare()
        with locked(self.trial), self.assertRaisesRegex(ValueError, "正在写入"):
            dispatch(self.args)
        unknown = self.trial / "user"
        unknown.write_text("keep")
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.assertEqual(unknown.read_text(), "keep")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_head_drift(self):
        self.prepare()
        def change(landing):
            data = self.review(landing)
            data["checks"][0]["run"] = lambda: self.commit("peer") is None
            return data
        self.host["review"] = change
        with self.assertRaisesRegex(ValueError, "现场变化"):
            dispatch(self.args)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)
        self.assertNotEqual(self.head, self.base)

    def test_mandatory_landing_and_invalid_signature(self):
        self.prepare()
        def formal(landing):
            data = self.review(landing)
            check, = data["checks"]
            check.update(formal=True)
            if landing["phase"] == "landed":
                check["run"] = lambda: self.runs.append("formal") is not None
            return data
        self.host["review"] = formal
        with self.assertRaisesRegex(ValueError, "落地检查失败"):
            dispatch(self.args)
        self.assertEqual(self.runs, ["trial", "formal"])
        journal = next(self.feature.glob(".sdd-trial-*"))
        data = json.loads(journal.read_bytes())
        data["signature"] = "0" * 64
        journal.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "签名"):
            dispatch(self.args)
        self.assertEqual(self.call("status", self.feature)["ready"], [])

    def test_unverified_anchor(self):
        self.prepare()
        import yaml
        key = yaml.safe_load(self.path.read_text().split("---")[1])["claim"]["signature"]
        (self.feature / "execution.yaml").write_text(
            yaml.safe_dump({key: dict(format_version=1, signature="forged")}))
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_startup_entry(self):
        import os
        from types import SimpleNamespace
        from execution import test_startup, test_ownership
        from scripts.lib import startup

        fixture = test_startup.Startup()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.prepare[-1] = "parallel"
        fixture.apply(fixture.prepare)
        source, trial = fixture.root / "worker", fixture.root / "trial"
        fixture.apply(fixture.start(source, "--branch", "task"))
        self.repo = fixture.main
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("worktree", "add", "-qb", "trial", trial)
        (source / "01").write_text("change")
        self.git("-C", source, "add", "01")
        self.git("-C", source, "commit", "-qm", "task")
        fixture.call("update", fixture.feature, "01", "--worker", "w", "--from", "claimed",
                     "--to", "implemented", *test_ownership.version(fixture.ticket))
        self.runs = []
        host = dict(source=source, trial=trial, branch="trial", target="main",
                    review=self.review, sync={})
        self.enterContext(patch.dict(os.environ, SDD_TOKEN=fixture.token))
        self.enterContext(patch.object(integration, "CROSS_POLICY", lambda key: host))
        data = dict(run="r", workspace=str(self.repo), base=fixture.base, expected_head=fixture.base,
                    self_check="pass", commit=self.git("-C", source, "rev-parse", "HEAD"))

        def invoke(apply):
            args = SimpleNamespace(operation="integrate", issue="01", feature=fixture.feature,
                                   root=None, apply=apply)
            return startup.review(args, data)

        preview = invoke(False)
        self.assertIn("revision", preview)
        data.update(preview["ticket_version"], revision=preview["revision"],
                    authorized=True, host_confirmed=True)
        result = invoke(True)
        self.assertIn("integrated", result["completed"])
        self.assertEqual(result["candidate"], self.git("-C", trial, "rev-parse", "HEAD"))

    def test_trial_not_landing(self):
        self.prepare()
        dispatch(self.args)
        self.assertEqual(self.record()["trial"]["review"]["checks"][0]["source"], "trial")
