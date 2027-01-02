import json
import unittest

from recovery import test_recovery
from execution.test_ownership import version


class Dispatch(test_recovery.RecoveryFixture):
    def setUp(self):
        # The ordinary dispatch path does not request enhanced baselines.
        super().setUp()
        self.old, self.token = self.token, ""
        self.args = ["session-recover", self.feature]
        self.report.rename(self.root / "unused-fixture")

    def call(self, *args, **kwargs):
        if args[0] != "baseline":
            return test_recovery.RecoveryFixture.call(self, *args, **kwargs)

    def test_approved_transfer(self):
        prior = json.loads((self.feature / ".sdd-owner").read_bytes())
        plan = self.call(*self.args)
        self.call(*self.args, "--approve", "wrong", fail=True)
        self.assertEqual(self.call(*self.args)["digest"], plan["digest"])
        result = self.call(*self.args, "--approve", plan["digest"])
        self.assertEqual(self.call("status", self.feature)["ready"], ["01"])
        owner = json.loads((self.feature / ".sdd-owner").read_bytes())
        self.assertEqual(prior["run"], owner["run"])
        self.assertNotEqual(prior["proof"], owner["proof"])
        self.token = self.old
        self.call("release", self.feature, fail=True)
        self.token = result["token"]
        self.call("release", self.feature)

    def test_resume_after_writer_exchange(self):
        from unittest.mock import patch
        from scripts.lib.recovery import transfer
        from scripts.lib.cli import main
        import os
        plan = self.call(*self.args)
        publish = transfer.publish

        def stop_after_writer(file, *args, **kwargs):
            result = publish(file, *args, **kwargs)
            if file.name == ".sdd-writer":
                raise InterruptedError("simulation")
            return result

        with patch.object(transfer, "publish", stop_after_writer), patch.dict(os.environ, SDD_TOKEN=""):
            self.assertEqual(main([*map(str, self.args), "--approve", plan["digest"]]), 1)
        before = version(self.ticket)
        self.token = self.old
        self.call("release", self.feature, fail=True)
        self.token = ""
        resumed = self.call(*self.args)
        self.assertTrue(resumed["interrupted"])
        def interrupt_again(file, *args, **kwargs):
            result = publish(file, *args, **kwargs)
            if file.name == ".sdd-recovery.json":
                raise InterruptedError("second crash")
            return result

        with patch.object(transfer, "publish", interrupt_again):
            self.assertEqual(main([*map(str, self.args), "--approve", resumed["digest"]]), 1)
        final = self.call(*self.args)
        self.call(*self.args, "--approve", final["digest"])
        self.assertEqual(version(self.ticket), before)

    def test_same_content_external_change(self):
        import os
        from unittest.mock import patch
        from scripts.lib.recovery import transfer
        from scripts.lib.cli import main
        plan = self.call(*self.args)
        publish = transfer.publish

        def interrupt(file, *args, **kwargs):
            result = publish(file, *args, **kwargs)
            if file == self.ticket:
                raise InterruptedError("simulation")
            return result

        with patch.object(transfer, "publish", interrupt):
            self.assertEqual(main([*map(str, self.args), "--approve", plan["digest"]]), 1)
        os.utime(self.ticket, ns=(1000000000, 1000000000))
        self.call(*self.args, fail=True)

    def test_approval_drift_and_auto_denied(self):
        plan = self.call(*self.args)
        self.call(*self.args, "--auto", fail=True)
        (self.main / "unknown").write_text("changed")
        self.call(*self.args, "--approve", plan["digest"], fail=True)
        self.assertFalse((self.feature / ".sdd-recovery.json").exists())

    def test_trusted_thread_auto(self):
        from unittest.mock import patch
        from scripts.lib.cli import main
        import os
        identity = dict(machine="local", host="app", thread="one")
        for path in (self.feature / ".sdd-owner", self.main / ".sdd-writer"):
            doc = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(doc, session=identity)))
        before = [version(self.feature / ".sdd-owner"), version(self.main / ".sdd-writer")]
        with patch("scripts.lib.recovery.session.verified_identity", return_value=identity), \
                patch.dict(os.environ, SDD_TOKEN=""):
            self.assertEqual(main([*map(str, self.args), "--auto"]), 1)
        self.assertEqual(before, [version(self.feature / ".sdd-owner"), version(self.main / ".sdd-writer")])
        plan = self.call(*self.args)
        self.assertFalse(plan["automatic"])

    def test_approval_is_required_after_preflight(self):
        before = version(self.ticket)
        plan = self.call(*self.args)
        self.assertFalse(plan["automatic"])
        self.assertEqual(before, version(self.ticket))
        self.assertFalse((self.feature / ".sdd-recovery.json").exists())

        result = self.call(*self.args, "--approve", plan["digest"])
        self.assertEqual(result["recovered"], ["01"])

    def test_unknown_document_cannot_be_auto_approved_by_owned_flag(self):
        from unittest.mock import patch
        from scripts.lib.cli import main
        import os
        identity = dict(machine="local", host="app", thread="one")
        for path in (self.feature / ".sdd-owner", self.main / ".sdd-writer"):
            doc = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(doc, session=identity)))
        draft = self.feature / "design.md"
        draft.write_text("unknown")
        before = version(self.ticket)
        with patch("scripts.lib.recovery.session.verified_identity", return_value=identity), \
                patch.dict(os.environ, SDD_TOKEN=""):
            self.assertEqual(main([*map(str, self.args), "--owned", str(draft), "--auto"]), 1)
        self.assertEqual(before, version(self.ticket))

    def test_worker_writer_is_not_an_owned_change(self):
        plan = self.call(*self.args)
        other = self.call("acquire", self.other, "--workspace", self.work, "--run", "other")
        before = version(self.ticket)
        for flags in ([], ["--owned", self.work / ".sdd-writer"],
                      ["--approve", plan["digest"]], ["--auto"]):
            self.call(*self.args, *flags, fail=True)
        self.assertEqual(before, version(self.ticket))
        self.token = other["token"]
        self.call("release", self.other)
        self.token = ""
        self.assertTrue(self.call(*self.args)["ready"])
        (self.work / ".sdd-writer").write_text("broken")
        self.call(*self.args, fail=True)

    def test_unowned_materials(self):
        other = self.main / ".sdd/spec-other/notes"
        other.parent.mkdir(parents=True)
        other.write_text("unknown")
        (self.main / ".git/info/exclude").write_text(".sdd/\n")
        proof = self.feature / "evidence/unknown.txt"
        proof.write_text("unknown")
        plan = self.call(*self.args)
        self.assertTrue({str(other), str(proof)}.issubset(plan["unknown"]))
        self.assertFalse(plan["ready"])

    def test_without_baseline(self):
        plan = self.call(*self.args)
        self.assertEqual(set(plan["trees"]), {str(self.main), str(self.work)})
        self.assertFalse((self.feature / "execution.yaml").exists())
        writer = self.main / ".sdd-writer"
        writer.write_text("null")
        self.call(*self.args, fail=True)


class SingleTransfer(test_recovery.RecoveryFixture):
    single = True
    call = Dispatch.call
    def setUp(self):
        super().setUp()
        self.old, self.token = self.token, ""
        self.args = ["session-recover", self.feature]
        self.report.rename(self.root / "unused-fixture")

    def test_pending_batch_prevents_reclaim_even_with_prior_approval(self):
        plan = self.call(*self.args)
        saved = version(self.ticket)
        marker = self.feature / ".publish-pending.json"
        marker.write_text("broken")
        for options in ([], ["--owned", marker], ["--approve", plan["digest"]], ["--auto"]):
            result = self.call(*self.args, *options, fail=True)
            self.assertIn("未核验发布批次", str(result))
        self.assertEqual(version(self.ticket), saved)
        self.assertFalse((self.feature / ".sdd-recovery.json").exists())

    def test_interrupted_single(self):
        import yaml
        from scripts.lib.recovery import transfer
        from scripts.lib.cli import main
        from unittest.mock import patch

        publish = transfer.publish

        def stop_after_claim(file, *args, **kwargs):
            result = publish(file, *args, **kwargs)
            if file == self.ticket:
                raise InterruptedError("simulation")
            return result

        plan = self.call(*self.args)
        with patch.object(transfer, "publish", stop_after_claim):
            self.assertEqual(main([*map(str, self.args), "--approve", plan["digest"]]), 1)
        ticket_version = version(self.ticket)
        first = yaml.safe_load(self.ticket.read_text().split("---")[1])
        self.call(*self.acquire[:-1], self.main, fail=True)
        resumed = self.call(*self.args)
        self.token = self.call(*self.args, "--approve", resumed["digest"])["token"]
        self.assertEqual(ticket_version, version(self.ticket))
        self.call("single-update", self.feature, "01", "--worker", "w", "--from",
                  "claimed", "--to", "implemented", *version(self.ticket))
        final = yaml.safe_load(self.ticket.read_text().split("---")[1])
        self.assertEqual(first["claim"]["started_at"], final["claim"]["started_at"])

    def test_implemented_single(self):
        self.token = self.old
        self.call("single-update", self.feature, "01", "--worker", "w", "--from",
                  "claimed", "--to", "implemented", *version(self.ticket))
        self.token = ""
        self.test_reclaim_single()

    def test_reclaim_single(self):
        import yaml
        before = yaml.safe_load(self.ticket.read_text().split("---")[1])
        plan = self.call(*self.args)
        self.token = self.call(*self.args, "--approve", plan["digest"])["token"]
        after = yaml.safe_load(self.ticket.read_text().split("---")[1])
        self.assertEqual(after["status"], "claimed")
        self.assertNotEqual(before["claim"]["signature"], after["claim"]["signature"])
        self.assertIn("凭据", after["reason"])
        args = ["single-update", self.feature, "01", "--worker", "w", "--from", "claimed",
                "--to", "implemented", *version(self.ticket)]
        new, self.token = self.token, self.old
        self.call(*args, fail=True)
        self.token = new
        self.call(*args)


class Cleanup(unittest.TestCase):
    def test_archive_only(self):
        from delivery import test_archive
        from scripts.lib.recovery.baseline import checksum

        fixture = test_archive.Archive("test_archive_preserves_materials_and_linked_followup")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        log = fixture.feature / ".sdd-recovery.json"
        doc = dict(format_version=1, feature=str(fixture.feature), history=[dict(reason="凭据遗失", retired={})], pending=None)
        log.write_text(json.dumps(dict(doc, checksum=checksum(doc))))
        fixture.archive()
        self.assertTrue(log.exists())
        fixture.archive("--apply")
        self.assertFalse((fixture.target / log.name).exists())


class NewEvidence(test_recovery.RecoveryFixture):
    default_root = True

    def test_distinct_evidence_names(self):
        self.token = ""
        args = ["session-recover", self.feature]
        plan = self.call(*args)
        self.token = self.call(*args, "--approve", plan["digest"])["token"]
        self.call("claim", self.feature, "01", "--worker", "w", "--base", self.base,
                  "--branch", "task", *version(self.ticket))
        (self.feature / "evidence/new.txt").write_text("fresh")
        self.call(*self.baseline[:-1], "evidence/new.txt")
        self.assertEqual(self.report.read_text(), "tests passed")


class Preflight(test_recovery.RecoveryFixture):
    def test_resume_after_retiring_anchor(self):
        from scripts.lib.recovery import transfer
        from scripts.lib.cli import main
        from unittest.mock import patch
        self.token = ""
        args = ["session-recover", self.feature]
        plan = self.call(*args)
        publish = transfer.publish

        def stop(file, *args, **kwargs):
            result = publish(file, *args, **kwargs)
            if file.name == "execution.yaml":
                raise InterruptedError("simulation")
            return result

        with patch.object(transfer, "publish", stop):
            self.assertEqual(main([*map(str, args), "--approve", plan["digest"]]), 1)
        before = version(self.feature / "execution.yaml")
        result = self.call(*args)
        self.call(*args, "--approve", result["digest"])
        self.assertEqual(before, version(self.feature / "execution.yaml"))

    def test_added_documents_need_explicit_ownership_and_fresh_approval(self):
        self.token = ""
        args = ["session-recover", self.feature]
        paths = [self.feature / name for name in ("plan.md", "design.md", "state.yaml")]
        for path in paths:
            path.write_text("stage: development")
        plan = self.call(*args)
        self.assertEqual(plan["unknown"], sorted(map(str, paths)))
        before = version(self.ticket)
        owned = [flag for path in paths for flag in ("--owned", path)]
        approval = self.call(*args, *owned)["digest"]
        paths[1].write_bytes(paths[1].read_bytes())
        self.call(*args, *owned, "--approve", approval, fail=True)
        self.assertEqual(before, version(self.ticket))
        self.assertFalse((self.feature / ".sdd-recovery.json").exists())

    def test_lost_token_cannot_rotate_after_same_content_spec_edit(self):
        import os
        self.token = ""
        path = self.feature / "spec.md"
        os.utime(path, ns=(1000000000, 1000000000))
        before = version(self.ticket)
        self.call("session-recover", self.feature, fail=True)
        self.assertEqual(before, version(self.ticket))

    def test_unknown_document_in_baseline_stops_rotation(self):
        import yaml
        self.token = ""
        path = self.feature / "execution.yaml"
        records = yaml.safe_load(path.read_bytes())
        next(iter(records.values()))["documents"]["other.md"] = None
        path.write_text(yaml.safe_dump(records))
        before = version(self.ticket)
        self.call("session-recover", self.feature, fail=True)
        self.assertEqual(before, version(self.ticket))

    def test_committed_worker_resumes_at_intake_without_rolling_back_peer(self):
        import hashlib
        self.git(self.work, "commit", "--allow-empty", "-qm", "implementation")
        head = self.git(self.work, "rev-parse", "HEAD")
        self.git(self.main, "commit", "--allow-empty", "-qm", "independent ticket")
        peer = self.git(self.main, "rev-parse", "HEAD")
        report = self.feature / "evidence/local.txt"
        report.write_text(f"{head} tests passed")
        from scripts.api import requirements_digest
        record = dict(format_version=1, version=head, verdict="pass", dirty="clean",
                      commands="test", environment="local", results=["ok"],
                      requirements=requirements_digest(self.feature, "01"),
                      references={"evidence/local.txt": hashlib.sha256(report.read_bytes()).hexdigest()})
        self.write(self.ticket, dict(record, version=self.base))
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.write(self.ticket, record)
        before = version(self.ticket)
        self.assertEqual(self.call(*self.resume)["action"], "hold")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "integrate")
        draft = self.work / "draft"
        draft.write_text("unfinished")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.assertEqual(draft.read_text(), "unfinished")
        draft.rename(self.root / "saved")
        report.write_text("changed")
        self.assertEqual(self.call(*self.resume, *self.exited)["action"], "preserve")
        self.assertEqual(version(self.ticket), before)
        self.assertEqual(self.git(self.main, "rev-parse", "HEAD"), peer)

    def test_retire_old_anchor(self):
        import yaml
        old = yaml.safe_load((self.feature / "execution.yaml").read_bytes())
        self.token = ""
        args = ["session-recover", self.feature]
        plan = self.call(*args)
        self.token = self.call(*args, "--approve", plan["digest"])["token"]
        log = json.loads((self.feature / ".sdd-recovery.json").read_bytes())
        self.assertEqual(log["history"][-1]["retired"], old)
        self.assertIn(str(self.work), log["history"][-1]["baseline"]["trees"])
        records = yaml.safe_load((self.feature / "execution.yaml").read_bytes())
        self.assertTrue(set(old).isdisjoint(records))
        self.call("claim", self.feature, "01", "--worker", "w", "--base", self.base,
                  "--branch", "task", *version(self.ticket))
        self.call(*self.baseline)
        self.call(*self.resume)
        self.report.write_text("altered")
        self.call(*args, fail=True)


    def test_review_dirty_paths_and_evidence(self):
        args = ["session-recover", self.feature]
        self.token = ""
        file = self.work / "draft"
        file.write_text("mine")
        before = version(self.ticket)
        report = self.call(*args)
        self.assertEqual(report["unknown"], [str(file)])
        self.assertFalse(report["ready"])
        plan = self.call(*args, "--owned", file)
        self.assertTrue(plan["ready"])
        self.assertEqual(plan["changes"][str(file)][-1], version(file)[-1])
        self.assertEqual(plan["active"], ["01"])
        self.assertEqual(before, version(self.ticket))
        file.write_text("changed")
        self.assertNotEqual(plan["digest"], self.call(*args, "--owned", file)["digest"])
        self.report.write_text("drift")
        self.call(*args, fail=True)
