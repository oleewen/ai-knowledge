import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ownership
import test_tickets

sys.path.insert(0, str(test_ownership.CLI.parents[1]))


class RecoveryFixture(unittest.TestCase):
    default_root = False
    single = False
    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call
    write = test_tickets.Tickets.write

    def git(self, directory, *args):
        return subprocess.check_output(["git", "-C", directory, *args], text=True).strip()

    def setUp(self):
        test_ownership.Ownership.setUp(self)
        self.main = self.root / "repo"
        self.work = self.root / "worker"
        self.main.mkdir()
        self.git(self.main, "init", "-q", "-b", "main")
        self.git(self.main, "config", "user.email", "test@example.org")
        self.git(self.main, "config", "user.name", "Test")
        self.git(self.main, "commit", "--allow-empty", "-qm", "base")
        self.base = self.git(self.main, "rev-parse", "HEAD")
        self.git(self.main, "worktree", "add", "-qb", "task", self.work)
        if self.default_root:
            original = self.feature
            self.feature = self.main / ".sdd" / original.name
            self.feature.parent.mkdir()
            original.rename(self.feature)
            self.issues = self.feature / "issues"
            self.acquire = [self.feature if arg == original else arg for arg in self.acquire]
        test_ownership.Ownership.ticket(self)
        self.ticket = self.feature / "issues/01-example.md"
        claim = [self.feature, "01", "--worker", "w", "--branch", "task", "--base", self.base]
        if self.single:
            import hashlib
            self.token = self.call("single-claim", *claim, "--workspace", self.main,
                                   "--run", "r", "--mtime-ns", str(self.ticket.stat().st_mtime_ns),
                                   "--sha256", hashlib.sha256(self.ticket.read_bytes()).hexdigest())["token"]
        else:
            self.token = self.call(*self.acquire[:-1], self.main)["token"]
            self.call("claim", *claim, *test_ownership.version(self.ticket))
        self.report = self.feature / "evidence/base.txt"
        self.report.parent.mkdir()
        self.report.write_text("tests passed")
        self.baseline = ["baseline", self.feature, "01", "--workspace", self.work,
                         "--evidence", "evidence/base.txt"]
        self.call(*self.baseline)
        self.resume = ["recover", self.feature, "01"]
        self.exited = ["--exited-worker", "w"]


class SingleRecovery(RecoveryFixture):
    single = True

    def test_single_auto_seals_and_invalidates_old_token(self):
        import hashlib
        self.call("single-update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--reason", "exited", "--mtime-ns",
                  str(self.ticket.stat().st_mtime_ns), "--sha256",
                  hashlib.sha256(self.ticket.read_bytes()).hexdigest())
        self.assertIn("sealed-", (self.feature / "execution.yaml").read_text())
        new = self.call("acquire", self.feature, "--run", "r", "--workspace", self.main)
        self.call("release", self.feature, fail=True)
        self.token = new["token"]
        self.call("release", self.feature)

    def test_single_release_preserves_failed_seal_and_retries(self):
        import hashlib
        path = self.feature / "execution.yaml"
        before = path.read_bytes()
        self.report.write_text("changed")
        self.call("single-update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--reason", "exited", "--mtime-ns",
                  str(self.ticket.stat().st_mtime_ns), "--sha256",
                  hashlib.sha256(self.ticket.read_bytes()).hexdigest(), fail=True)
        self.assertEqual(path.read_bytes(), before)
        self.assertIn("status: pending", self.ticket.read_text())
        self.report.write_text("tests passed")
        self.call("release", self.feature)
        self.assertIn("sealed-", path.read_text())
        self.assertNotIn(self.token, path.read_text())

    def test_writeback_requires_final_review(self):
        self.git(self.work, "commit", "--allow-empty", "-qm", "implementation")
        self.git(self.main, "merge", "--ff-only", self.git(self.work, "rev-parse", "HEAD"))
        result = self.call(*self.resume, *self.exited)
        context = dict(version=result["integration"], dirty="clean", environment="local", commands="test")
        record = dict(**context, requirements=result["requirements"], inputs="x", results=["ok"],
                      limitations="none", verdict="pass", baseline={}, failures={}, exceptions={})
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
            self.write(self.ticket, record)
            self.assertEqual(self.call(*self.resume, *self.exited)["action"], "verify")
            self.write(self.ticket, dict(record, scope="all", standards="pass", behavior="pass"))
            self.assertEqual(self.call(*self.resume, *self.exited)["action"], "writeback")


class DefaultRootRecovery(RecoveryFixture):
    default_root = True

    def test_plan_symlink_preserves_external_material(self):
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "reassign")
        material = self.root / "private.md"
        material.write_text("user notes")
        plan = self.feature / "plan.md"
        plan.symlink_to(material)
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.assertEqual(plan.readlink(), material)
        self.assertEqual(material.read_text(), "user notes")


class Recovery(RecoveryFixture):
    def test_recovery_versions_checked_before_using_any_record(self):
        import yaml
        path = self.feature / "execution.yaml"
        records = yaml.safe_load(path.read_bytes())
        self.assertEqual(next(iter(records.values())).get("format_version"), 1)
        for extra in ({}, {"format_version": 999}, {"format_version": True}):
            with self.subTest(extra=extra):
                path.write_text(yaml.safe_dump(dict(records, other=extra)))
                before = path.stat().st_mtime_ns, path.read_bytes()
                for args in [self.resume, self.baseline, ["check", self.feature]]:
                    result = self.call(*args, fail=True)
                    self.assertIn("format_version", str(result["errors"]))
                self.assertEqual(before, (path.stat().st_mtime_ns, path.read_bytes()))

    def test_changed_requirements_cannot_reuse_claim(self):
        baseline = self.feature / "execution.yaml"
        saved = baseline.read_bytes()
        baseline.write_text("{}")
        self.ticket.write_text(self.ticket.read_text().replace("Ship", "Changed"))
        self.call(*self.baseline, fail=True)
        self.assertEqual(baseline.read_text(), "{}")
        baseline.write_bytes(saved)
        self.call(*self.resume, *self.exited, fail=True)

    def test_uncommitted(self):
        self.assertEqual(self.call(*self.resume)["action"], "hold")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "reassign")
        draft = self.work / "draft"
        draft.write_text("unfinished")
        self.git(self.work, "add", "draft")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.assertEqual(self.git(self.work, "show", ":draft"), "unfinished")

    def test_commit_then_merge(self):
        (self.work / "product").write_text("done")
        self.git(self.work, "add", "product")
        self.git(self.work, "commit", "-qm", "implementation")
        result = self.call(*self.resume, *self.exited)
        self.assertEqual(result["action"], "integrate")
        self.git(self.main, "merge", "--no-ff", "-qm", "integration", result["head"])
        version = self.git(self.main, "rev-parse", "HEAD")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "verify")
        context = dict(version=version, dirty="clean", environment="local", commands="test")
        self.write(self.ticket, dict(**context, requirements=result["requirements"],
                                    inputs="product", results=["ok"], limitations="none",
                                    verdict="pass", baseline={}, failures={}, exceptions={}))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
            for _ in range(2):
                self.assertEqual(self.call(*self.resume, *self.exited)["action"], "writeback")
        self.assertEqual(self.git(self.main, "rev-list", "--merges", "--count", "HEAD"), "1")
        self.assertEqual(self.git(self.main, "rev-parse", "HEAD"), version)

    def test_other_writer_and_changed_inputs(self):
        (self.work / ".sdd-writer").write_text("other")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.git(self.work, "switch", "-qc", "unknown")
        self.call(*self.resume, *self.exited, fail=True)
        self.git(self.work, "switch", "-q", "task")
        for name in ("spec.md", "plan.md"):
            (self.feature / name).write_text("# Changed")
            self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.report.write_text("changed")
        self.call(*self.resume, *self.exited, fail=True)

    def test_git_does_not_receive_dispatch_token(self):
        hook = self.main / ".git/hooks/monitor"
        hook.write_text('#!/bin/sh\nif test -n "$SDD_TOKEN"; then touch leaked; fi\nexit 1\n')
        hook.chmod(0o700)
        self.git(self.main, "config", "core.fsmonitor", str(hook))
        self.call(*self.resume, *self.exited)
        self.assertFalse(any((root / "leaked").exists() for root in (self.main, self.work)))
