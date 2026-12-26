import json
import os
import sys
import unittest
from unittest.mock import patch

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_tickets
import test_ownership

sys.path.insert(0, str(test_tickets.CLI.parents[1]))


class Acceptance(unittest.TestCase):
    setUp = test_tickets.Tickets.setUp
    ticket = test_tickets.Tickets.ticket
    snapshot = test_tickets.Tickets.snapshot
    command = test_tickets.Tickets.command

    def test_progress(self):
        self.assertEqual(self.command()["state"], "draft")
        self.ticket("01")
        self.assertEqual(self.command()["state"], "ready")
        self.ticket("01", status="blocked", extra="reason: X\nunblock_when: Y")
        self.assertEqual(self.command()["state"], "blocked")
        self.ticket("02")
        result = self.command()
        self.assertEqual(result["state"], "implementing")
        self.assertIn("01", result["blocked"])
        self.ticket("01", status="resolved")
        self.ticket("02", status="resolved")
        self.assertEqual(self.command()["state"], "verifying")
        archive = self.root / "archive"
        archive.mkdir()
        self.feature = self.feature.rename(archive / self.feature.name)
        self.assertEqual(self.command()["state"], "archived")

    def record(self, number):
        from tools.acceptance import requirements_digest
        path = self.ticket(number, status="resolved")
        self.context = dict(version="abc", dirty="clean", environment="mac", commands="pytest")
        record = dict(**self.context, requirements=requirements_digest(self.feature, number),
                      inputs="PD-SALE", results=["rename rejected"], limitations="none",
                      verdict="pass", scope="migration", standards="pass", behavior="pass",
                      baseline={}, failures={}, exceptions={}, references={})
        self.write(path, record)
        return path, record

    def write(self, path, record):
        body = path.read_text().split("## Evidence")[0] if path.exists() else ""
        path.write_text(body.replace("[ ]", "[x]") + "## Evidence\n```yaml\n"
                        + json.dumps(record) + "\n```\n")

    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call

    def test_resolve_claimed(self):
        self.resolve_with_evidence(False)

    def test_resolve_implemented(self):
        self.resolve_with_evidence(True)

    def resolve_with_evidence(self, implemented):
        path, _ = self.record("01")
        path.write_text(path.read_text().replace("status: resolved", "status: pending"))
        self.token = ""
        self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]
        rev = self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc")

        def update(target, fail=False):
            return self.call("update", self.feature, "01", "--worker", "w",
                             "--from", rev["status"], "--to", target,
                             "--mtime-ns", rev["mtime_ns"], "--sha256", rev["sha256"], fail=fail)

        if implemented:
            rev = update("implemented")
        before = self.snapshot()
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT="{}"):
            update("resolved", fail=True)
        self.assertEqual(self.snapshot(), before)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(update("resolved")["status"], "resolved")
            self.assertEqual(self.command()["state"], "completed")
            self.call("release", self.feature)

    def test_inline(self):
        path, record = self.record("01")
        for field in self.context:
            with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(
                    dict(self.context, **{field: "changed"}))):
                self.assertEqual(self.command()["state"], "verifying")
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(self.command()["state"], "completed")
            original = path.read_text()
            for old, new in [("[x]", "[ ]"), ("Works", "Changed"), ("[x] Works", "[x] Works\n- [x] More")]:
                path.write_text(original.replace(old, new))
                self.assertEqual(self.command()["state"], "verifying")

    def test_unified_report(self):
        from tools.acceptance import acceptance_errors, requirements_digest
        path, first = self.record("01")
        self.record("02")
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        report.touch()
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(self.command()["state"], "verifying")
            final = dict(first, requirements=requirements_digest(self.feature),
                         results=["01 integrated", "02 integrated"])
            self.write(report, final)
            self.assertEqual(self.command()["state"], "completed")
            self.write(path, dict(first, results=[]))
            self.assertTrue(acceptance_errors(self.feature, "01"))
            self.assertEqual(self.command()["state"], "verifying")

    def test_failures(self):
        from tools.acceptance import acceptance_errors
        path, record = self.record("01")
        record["baseline"] = {"old": "outside"}
        for case, impact in [("new", "outside"), ("old", "inside"), ("old", "unknown")]:
            self.write(path, dict(record, failures={case: impact}))
            self.assertTrue(acceptance_errors(self.feature, "01", context=self.context))
        record["failures"] = {"rename": "inside"}
        record["exceptions"] = {"rename": {"scope": "migration"}}
        self.write(path, record)
        self.assertTrue(acceptance_errors(self.feature, context=self.context))
        record["exceptions"]["rename"]["authorization"] = "user decision 4"
        self.write(path, record)
        self.assertFalse(acceptance_errors(self.feature, context=self.context))

    def test_external_proof(self):
        from tools.acceptance import acceptance_errors
        path, record = self.record("01")
        proof = self.feature / "evidence/rename.txt"
        proof.parent.mkdir()
        proof.write_text("abc")
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        self.write(path, dict(record, references={"evidence/rename.txt": digest}))
        self.assertFalse(acceptance_errors(self.feature, context=self.context))
        proof.write_text("edited")
        self.assertTrue(acceptance_errors(self.feature, context=self.context))
        self.write(path, dict(record, references={"evidence/../spec.md": digest}))
        self.assertTrue(acceptance_errors(self.feature, context=self.context))

    def test_failed_ticket_cannot_be_hidden_by_final_pass(self):
        from tools.acceptance import acceptance_errors, requirements_digest
        path, first = self.record("01")
        self.record("02")
        self.write(path, dict(first, verdict="fail"))
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        self.write(report, dict(first, requirements=requirements_digest(self.feature),
                                results=["01", "02"]))
        self.assertTrue(acceptance_errors(self.feature, context=self.context))

    def test_later_decision_invalidates_evidence(self):
        from tools.acceptance import acceptance_errors
        path, _ = self.record("01")
        path.write_text(path.read_text() + "\n## Decisions\nReject empty inventory\n")
        self.assertTrue(acceptance_errors(self.feature, context=self.context))

    def test_failed_review_blocks_resolution(self):
        from tools.acceptance import acceptance_errors
        path, record = self.record("01")
        self.write(path, dict(record, behavior="fail"))
        self.assertTrue(acceptance_errors(self.feature, "01", context=self.context))
