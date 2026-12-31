"""An abandoned dispatch is quarantined without manufacturing a normal seal."""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ownership
import test_recovery
from scripts.lib.recovery.abandon import abandon
from scripts.lib.acceptance import requirements_digest
from scripts.lib.recovery.baseline import verify_closed


class Abandon(unittest.TestCase):
    git = test_recovery.RecoveryFixture.git
    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call

    def setUp(self):
        test_ownership.Ownership.setUp(self)
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "config", "user.email", "test@example.org")
        self.git(self.root, "config", "user.name", "Test")
        self.git(self.root, "commit", "--allow-empty", "-qm", "base")
        base = self.git(self.root, "rev-parse", "HEAD")
        for feature in (self.feature, self.other):
            name = feature.name
            main = self.root / (name + "-integration")
            work = self.root / (name + "-worker")
            for folder in (main, work):
                self.git(self.root, "worktree", "add", "-qb", folder.name, folder)
            ticket = test_ownership.Ownership.ticket(SimpleNamespace(feature=feature))
            self.token = self.call("acquire", feature, "--workspace", main, "--run", name)["token"]
            self.call("claim", feature, "01", "--worker", "w", "--branch", work.name,
                      "--base", base, *test_ownership.version(ticket))
            (feature / "evidence").mkdir()
            (feature / "evidence/base.txt").write_text("verified")
            self.call("baseline", feature, "01", "--workspace", work, "--evidence", "evidence/base.txt")
            if feature == self.feature:
                self.ticket, self.writer, self.work = ticket, main / ".sdd-writer", work
        self.git(main, "commit", "--allow-empty", "-qm", "done")
        self.git(self.root, "merge", "--ff-only", main.name)
        record = dict(format_version=1, requirements=requirements_digest(feature, "01"),
                      version=self.git(main, "rev-parse", "HEAD"), dirty="clean",
                      environment="fixture", commands="test", results=["ok"],
                      verdict="pass", standards="pass", behavior="pass")
        def report():
            return "\n## Evidence\n\n```yaml\n" + yaml.safe_dump(record) + "```\n"
        ticket.write_text(ticket.read_text().replace("[ ]", "[x]") + report())
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(record)):
            self.call("update", feature, "01", "--worker", "w", "--from", "claimed",
                      "--to", "resolved", *test_ownership.version(ticket))
        self.call("release", feature)
        self.token = ""
        self.args = ["abandon", self.feature, "01", "--continuation", self.other]
        self.approval = self.call(*self.args)["approval"]
        self.apply = [*self.args, "--approve", self.approval, "--dispatcher-exited",
                      "--exited-worker", "w"]

    def test_authorized_only_and_preservation(self):
        old = self.ticket.read_bytes()
        self.call(*self.apply[:-3], fail=True)
        self.call(*self.apply[:-1], "unknown", fail=True)
        self.assertEqual(self.ticket.read_bytes(), old)
        result = self.call(*self.apply)
        self.assertTrue(result["released"])
        self.assertEqual(self.call("status", self.feature)["statuses"]["01"], "blocked")
        for path in (self.writer, self.feature / ".sdd-owner"):
            self.assertIsNone(json.loads(path.read_bytes()))
        record = yaml.safe_load((self.feature / "execution.yaml").read_bytes())[result["record"]]
        self.assertEqual(record["ticket"].encode(), old)
        verify_closed(self.feature)
        self.call(*self.apply, fail=True)
        self.token = self.call("acquire", self.feature, "--run", "new",
                               "--workspace", self.writer.parent)["token"]
        self.call("release", self.feature)

    def test_drift(self):
        (self.work / "local").write_text("do not touch")
        self.call(*self.apply, fail=True)
        self.assertTrue(json.loads(self.writer.read_bytes()))

    def test_changed_proof(self):
        (self.other / "evidence/base.txt").write_text("changed")
        self.call(*self.apply, fail=True)

    def test_stale_approval(self):
        self.ticket.write_bytes(self.ticket.read_bytes() + b"\r\n")
        self.call(*self.apply, fail=True)

    def test_pair_failure_restores_files(self):
        paths = [self.ticket, self.writer, self.feature / ".sdd-owner", self.feature / "execution.yaml"]
        before = [p.read_bytes() for p in paths]
        args = SimpleNamespace(feature=self.feature, issue="01", continuation=self.other,
                               approve=self.approval, root=None, exited_worker="w", dispatcher_exited=True)
        with patch("scripts.lib.recovery.abandon.publish_pair", side_effect=OSError), self.assertRaises(OSError):
            abandon(args)
        self.assertEqual([p.read_bytes() for p in paths], before)

    def test_design_added_after_preview_preserves_both_owners(self):
        paths = [self.ticket, self.writer, self.feature / ".sdd-owner", self.feature / "execution.yaml"]
        before = [test_ownership.version(path) for path in paths]
        (self.feature / "design.md").write_text("# Draft")
        self.call(*self.apply, fail=True)
        self.assertEqual(before, [test_ownership.version(path) for path in paths])
