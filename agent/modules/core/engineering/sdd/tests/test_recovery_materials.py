import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ownership
import test_recovery


class RecoveryMaterials(unittest.TestCase):
    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call
    git = test_recovery.Recovery.git

    def setUp(self):
        test_ownership.Ownership.setUp(self)
        env = patch.dict(os.environ, HOME=str(self.root), XDG_CONFIG_HOME=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        self.main = self.root / "repo"
        self.main.mkdir()
        self.git(self.main, "init", "-q", "-b", "main")
        self.git(self.main, "config", "user.email", "test@example.org")
        self.git(self.main, "config", "user.name", "Test")
        self.git(self.main, "commit", "--allow-empty", "-qm", "base")
        (self.main / ".sdd").mkdir()
        self.feature = self.feature.rename(self.main / ".sdd/feature-one")
        (self.feature / "plan.md").write_text("# Plan")
        test_ownership.Ownership.ticket(self)
        test_ownership.Ownership.ticket(self, "02")
        (self.feature / "evidence").mkdir()
        (self.feature / "evidence/base.txt").write_text("passed")
        self.token = self.call("acquire", self.feature, "--run", "r",
                               "--workspace", self.main)["token"]

        self.baseline = ["baseline", self.feature, "01", "--workspace", self.main,
                         "--evidence", "evidence/base.txt"]
        self.resume = ["recover", self.feature, "01", "--exited-worker", "w"]

    def test_default_feature_in_clean_repository(self):
        self.claim()
        self.call(*self.baseline)
        self.assertEqual(self.call(*self.resume)["action"], "reassign")

    def test_unknown_execution_record_blocks_baseline(self):
        self.claim()
        (self.feature / "execution.yaml").write_text("notes: unfinished\n")
        self.call(*self.baseline, fail=True)

    def test_unrelated_work_blocks_baseline_and_recovery(self):
        self.claim()
        for name in ("draft", ".sdd/feature-two/spec.md", ".sdd/feature-one/issues/notes.md",
                     ".sdd/feature-one/evidence/other.txt", ".sdd/feature-one/私有\n草稿"):
            with self.subTest(name=name):
                path = self.main / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("unfinished")
                self.call(*self.baseline, fail=True)
                path.rename(self.root / path.name)
        self.call(*self.baseline)
        for path in (self.main / "draft", self.feature / "evidence/other.txt",
                     self.main / ".sdd/feature-two/spec.md", self.feature / "issues/notes.md"):
            with self.subTest(path=path):
                path.write_text("unfinished")
                self.assertEqual(self.call(*self.resume)["action"], "preserve")
                path.rename(self.root / ("saved-" + path.name))

    def test_staged_material_is_user_work(self):
        self.claim()
        self.call(*self.baseline)
        self.git(self.main, "add", ".sdd/feature-one/spec.md")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_dangling_plan_link_is_not_verified_material(self):
        plan = self.feature / "plan.md"
        plan.rename(self.root / "plan.md")
        self.claim()
        self.call(*self.baseline)
        plan.symlink_to("missing")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def claim(self, issue="01", worker="w"):
        return self.call("claim", self.feature, issue, "--worker", worker, "--base",
                         self.git(self.main, "rev-parse", "HEAD"))

    def test_parallel_claims_verify_each_others_evidence(self):
        self.claim()
        self.claim("02", "other")
        self.call(*self.baseline)
        second = self.feature / "evidence/second.txt"
        second.write_text("second passed")
        self.call("baseline", self.feature, "02", "--workspace", self.main,
                  "--evidence", "evidence/second.txt")
        self.assertEqual(self.call(*self.resume)["action"], "reassign")
        self.assertEqual(self.call("recover", self.feature, "02", "--exited-worker",
                                   "other")["action"], "reassign")
        second.write_text("user edit")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_tracked_ticket_edit_is_preserved(self):
        ticket = self.feature / "issues/02-example.md"
        self.git(self.main, "add", ticket)
        self.git(self.main, "commit", "-qm", "track second ticket")
        self.claim()
        self.call(*self.baseline)
        ticket.write_bytes(ticket.read_bytes() + b"draft")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_reacquire_cannot_trust_old_records(self):
        rev = self.claim()
        self.call(*self.baseline)
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--mtime-ns", rev["mtime_ns"], "--sha256",
                  rev["sha256"], "--reason", "worker exited")
        self.call("release", self.feature)
        self.token = self.call("acquire", self.feature, "--run", "next",
                               "--workspace", self.main)["token"]
        self.claim()
        self.call(*self.baseline, fail=True)
