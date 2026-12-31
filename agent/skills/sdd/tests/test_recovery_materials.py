import hashlib
import json
import subprocess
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
        self.feature = self.feature.rename(self.main / ".sdd/spec-one")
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

    def test_session_recovery_preserves_spec_added_after_baseline(self):
        spec = self.feature / "spec.md"
        spec.rename(self.root / "original.md")
        (self.feature / "plan.md").rename(self.root / "plan.md")
        self.claim()
        self.call(*self.baseline)
        self.token = ""
        spec.write_text("# 外部新增")
        paths = [spec, self.feature / ".sdd-owner", self.feature / "issues/01-example.md"]
        before = list(map(test_ownership.version, paths))
        result = self.call("session-recover", self.feature, fail=True)
        self.assertIn("spec.md", str(result["errors"]))
        self.assertEqual(before, list(map(test_ownership.version, paths)))

    def test_default_feature_in_clean_repository(self):
        self.claim()
        self.call(*self.baseline)
        self.assertEqual(self.call(*self.resume)["action"], "reassign")

    def test_verified_external_acceptance_is_not_unrelated_work(self):
        self.claim()
        self.call(*self.baseline)
        ticket = self.feature / "issues/01-example.md"
        report = self.feature / "evidence/check.txt"
        report.write_text("passed")
        from scripts.lib.acceptance import requirements_digest
        record = dict(version="v", dirty="clean", environment="local", commands="test",
                      inputs="case", results=["ok"], limitations="none", verdict="pass",
                      requirements=requirements_digest(self.feature, "01"), baseline={},
                      failures={}, exceptions={},
                      references={"evidence/check.txt": hashlib.sha256(report.read_bytes()).hexdigest()})
        test_recovery.Recovery.write(self, ticket, record)
        self.assertEqual(self.call(*self.resume)["action"], "reassign")
        report.write_text("draft")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")
        self.assertEqual(report.read_text(), "draft")
        report.rename(self.root / "external-draft")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_stale_inline_result_on_other_ticket_does_not_block_recovery(self):
        other = self.feature / "issues/02-example.md"
        test_recovery.Recovery.write(self, other, {"requirements": "prior", "references": {}})
        self.claim()
        self.call(*self.baseline)
        self.assertEqual(self.call(*self.resume)["action"], "reassign")

    def test_unknown_execution_record_blocks_baseline(self):
        self.claim()
        (self.feature / "execution.yaml").write_text("notes: unfinished\n")
        self.call(*self.baseline, fail=True)

    def test_unrelated_work_blocks_baseline_and_recovery(self):
        self.claim()
        for name in ("draft", ".sdd/spec-two/spec.md", ".sdd/spec-one/issues/notes.md",
                     ".sdd/spec-one/evidence/other.txt", ".sdd/spec-one/私有\n草稿"):
            with self.subTest(name=name):
                path = self.main / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("unfinished")
                self.call(*self.baseline, fail=True)
                path.rename(self.root / path.name)
        self.call(*self.baseline)
        for path in (self.main / "draft", self.feature / "evidence/other.txt",
                     self.main / ".sdd/spec-two/spec.md", self.feature / "issues/notes.md"):
            with self.subTest(path=path):
                path.write_text("unfinished")
                self.assertEqual(self.call(*self.resume)["action"], "preserve")
                path.rename(self.root / ("saved-" + path.name))

    def test_recovery_exempts_verified_stage_records_across_tasks(self):
        (self.main / ".git/info/exclude").write_text(".sdd/evidence/\n")
        self.claim()
        paths = []
        for name in ("first", "second"):
            result = subprocess.run(
                [sys.executable, "-B", test_ownership.CLI, "evidence-append",
                 "--workspace", self.main, "--new", name], cwd=self.main,
                input=json.dumps(dict(stage="impact", version="v1", dependencies={},
                                      result="passed", basis=["test"], body="ok")),
                capture_output=True, text=True, check=True)
            paths.append(Path(json.loads(result.stdout)["path"]))
        self.call(*self.baseline)
        self.assertEqual(self.call(*self.resume)["action"], "reassign")
        paths[1].write_bytes(paths[0].read_bytes())
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_staged_material_is_user_work(self):
        self.claim()
        self.call(*self.baseline)
        self.git(self.main, "add", ".sdd/spec-one/spec.md")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_dangling_plan_link_is_not_verified_material(self):
        plan = self.feature / "plan.md"
        plan.rename(self.root / "plan.md")
        self.claim()
        self.call(*self.baseline)
        plan.symlink_to("missing")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def claim(self, issue="01", worker="w"):
        path = self.feature / "issues" / f"{issue}-example.md"
        return self.call("claim", self.feature, issue, "--worker", worker, "--base",
                         self.git(self.main, "rev-parse", "HEAD"), *test_ownership.version(path))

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

    def test_reacquire_uses_only_fresh_signature(self):
        rev = self.claim()
        self.call(*self.baseline)
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--mtime-ns", rev["mtime_ns"], "--sha256",
                  rev["sha256"], "--reason", "worker exited")
        self.call("release", self.feature)
        self.token = self.call("acquire", self.feature, "--run", "next",
                               "--workspace", self.main)["token"]
        self.claim()
        self.call(*self.resume, fail=True)
        self.call(*self.baseline)
        self.assertEqual(self.call(*self.resume)["action"], "reassign")

    def finish(self):
        rev = self.claim()
        self.call(*self.baseline)
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--mtime-ns", rev["mtime_ns"], "--sha256",
                  rev["sha256"], "--reason", "worker exited")
        return self.feature / "execution.yaml"

    def test_interrupted_after_publish_only_original_holder_can_finish(self):
        from argparse import Namespace
        from scripts.lib import ownership
        path = self.finish()
        args = Namespace(action="release", feature=self.feature, root=None)
        with patch.dict(os.environ, SDD_TOKEN=self.token), patch.object(
                ownership, "publish_pair", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                ownership.dispatch(args)
        before = path.stat().st_mtime_ns, path.read_bytes()
        self.assertNotIn(self.token.encode(), before[1])
        self.assertIn(b"sealed-", before[1])
        self.call("claim", self.feature, "01", "--worker", "w", "--base", "v",
                  *test_ownership.version(self.feature / "issues/01-example.md"), fail=True)
        self.call("acquire", self.feature, "--run", "r", "--workspace", self.main, fail=True)
        self.call("release", self.feature)
        self.assertEqual(before, (path.stat().st_mtime_ns, path.read_bytes()))

    def test_truncated_live_record_prevents_release(self):
        path = self.finish()
        import yaml
        proof = next(iter(yaml.safe_load(path.read_bytes())))
        path.write_text(yaml.safe_dump({proof: {"format_version": 1}}))
        before = path.read_bytes()
        self.call("release", self.feature, fail=True)
        self.assertEqual(before, path.read_bytes())
        self.call("acquire", self.feature, "--run", "other", "--workspace", self.main, fail=True)

    def test_legacy_unsealed_and_drifted_history_block_acquire(self):
        path = self.finish()
        original = path.read_bytes()
        self.call("release", self.feature)
        sealed = path.read_bytes()
        acquire = ["acquire", self.feature, "--run", "r", "--workspace", self.main]
        for data in (original, sealed.replace(b"run: r", b"run: other")):
            path.write_bytes(data)
            self.call(*acquire, fail=True)
            self.assertEqual(path.read_bytes(), data)
        path.write_bytes(sealed)
        (self.feature / "evidence/base.txt").write_text("changed")
        self.call(*acquire, fail=True)

    def test_ignored_tree_has_same_safety_decisions(self):
        exclude = self.main / ".git/info/exclude"
        exclude.write_text(".sdd/\n")
        self.test_unrelated_work_blocks_baseline_and_recovery()
        self.assertEqual(exclude.read_text(), ".sdd/\n")

    def test_referenced_evidence_survives_ticket_rewrite(self):
        path = self.finish()
        ticket = self.feature / "issues/01-example.md"
        original = ticket.read_bytes()
        report = self.feature / "evidence/report.txt"
        report.write_bytes(b"ok")
        refs = {"evidence/report.txt": hashlib.sha256(b"ok").hexdigest()}
        test_recovery.Recovery.write(self, ticket, dict(references=refs))
        report.write_bytes(b"drift")
        before = path.read_bytes()
        self.call("release", self.feature, fail=True)
        self.assertEqual(before, path.read_bytes())
        report.write_bytes(b"ok")
        self.call("release", self.feature)
        ticket.write_bytes(original)
        self.token = self.call("acquire", self.feature, "--run", "r",
                               "--workspace", self.main)["token"]
        self.claim()
        self.call(*self.baseline)
        report.write_bytes(b"drift")
        self.assertEqual(self.call(*self.resume)["action"], "preserve")

    def test_status_does_not_load_execution_modules(self):
        import subprocess
        code = """import sys
sys.path.insert(0, sys.argv[1])
for name in ('scripts.lib.recovery.baseline', 'scripts.lib.archive', 'scripts.lib.ownership'):
    sys.modules[name] = None
from scripts.lib.cli import main
sys.exit(main(['status', sys.argv[2]]))
"""
        result = subprocess.run([sys.executable, "-B", "-c", code,
                                 test_ownership.CLI.parents[1], self.feature],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_active_claim_without_reservations_is_not_free(self):
        self.claim()
        for path in (self.feature / ".sdd-owner", self.main / ".sdd-writer"):
            path.write_text("null")
        self.call("acquire", self.feature, "--run", "r", "--workspace", self.main, fail=True)

    def test_original_signed_schema_and_repeated_run(self):
        import yaml
        from scripts.lib.ownership import signature
        path = self.finish()
        records = yaml.safe_load(path.read_bytes())
        proof, fields = next(iter(records.items()))
        fields.pop("issue")
        fields.pop("documents", None)
        fields.pop("signature")
        fields["signature"] = signature(self.token, proof, fields)
        path.write_text(yaml.safe_dump(records))
        self.call("release", self.feature)
        self.token = self.call("acquire", self.feature, "--run", "r",
                               "--workspace", self.main)["token"]
        self.finish()
        self.call("release", self.feature)
        history = yaml.safe_load(path.read_bytes())
        self.assertEqual(len(history), 2)
        self.assertTrue(all(k.startswith("sealed-") for k in history))
        self.assertIn(records, [item["baselines"] for item in history.values()])

    def test_signed_materials_reject_same_bytes_after_external_change(self):
        (self.feature / "design.md").write_text("# Design")
        (self.feature / "state.yaml").write_text("stage: development\n")
        self.claim()
        self.call(*self.baseline)
        before = test_ownership.version(self.feature / "execution.yaml")
        self.assertEqual(self.call(*self.resume)["action"], "reassign")
        for name in ("design.md", "state.yaml", "plan.md"):
            with self.subTest(name=name):
                path = self.feature / name
                stamp = path.stat().st_mtime_ns
                os.utime(path, ns=(stamp, stamp - 1000000000))
                self.assertEqual(self.call(*self.resume)["action"], "preserve")
                os.utime(path, ns=(stamp, stamp))
                self.assertEqual(self.call(*self.resume)["action"], "reassign")
        self.assertEqual(before, test_ownership.version(self.feature / "execution.yaml"))
