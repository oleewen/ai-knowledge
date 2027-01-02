import json
import os
import unittest
from unittest.mock import patch

from tickets import test_tickets
from workspace.test_workspace import snapshot


class StatusTests(unittest.TestCase):
    setUp = test_tickets.Tickets.setUp
    ticket = test_tickets.Tickets.ticket
    record = test_tickets.Tickets.record
    write = test_tickets.Tickets.write

    def test_completed_requires_evidence_and_does_not_imply_delivery(self):
        from scripts.api import status

        path, _ = self.record("01")
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            before = snapshot(self.root)
            result = status(self.root, explicit=self.feature)
            self.assertEqual(snapshot(self.root), before)
            self.assertEqual(result["state"], "completed")
            self.assertEqual(result["acceptance"], "completed")
            self.assertEqual(result["delivery"], "pending")
            self.assertEqual(result["stage"], "delivery")
            path.write_text(path.read_text().replace("[x]", "[ ]"))
            result = status(self.root, explicit=self.feature)
            self.assertNotEqual(result["acceptance"], "completed")
            self.assertTrue(result["errors"] or result["acceptance_errors"])

    def test_stale_checkpoint_does_not_override_ticket_or_grant_access(self):
        from scripts.api import status

        self.ticket("01")
        (self.feature / "state.yaml").write_text(
            "stage: delivery\nstep: archive\nissue: '01'\nexpected_status: resolved\n")
        before = snapshot(self.root)
        result = status(self.root, root=self.root)
        self.assertEqual(result["statuses"], {"01": "pending"})
        self.assertEqual(result["stage"], "development")
        self.assertEqual(result["next"], "reconcile")
        self.assertEqual(result["session"], "unoccupied")
        self.assertIn({"issue": "01", "expected": "resolved", "actual": "pending"},
                      result["discrepancies"])
        self.assertEqual(snapshot(self.root), before)

    def test_resume_design_and_query_progress_without_ticket(self):
        from scripts.api import status

        (self.feature / "design.md").write_text("draft")
        (self.feature / "state.yaml").write_text(
            "stage: development\nstep: review_design\ndelivery: completed\n")
        progress = status(self.root, root=".", view="progress")
        self.assertEqual(progress["step"], "review_design")
        self.assertEqual(progress["next"], "resume")
        self.assertEqual(progress["state"], "draft")
        self.assertNotIn("statuses", progress)
        self.assertEqual(status(self.root, root=".")["delivery"], "pending")

    def test_archived_is_explicit_only(self):
        from scripts.api import WorkspaceError, status

        archived = self.root / "archive" / self.feature.name
        archived.parent.mkdir()
        self.feature.rename(archived)
        with self.assertRaises(WorkspaceError):
            status(self.root, root=".")
        result = status(self.root, root=".", explicit="archive/spec-demo")
        self.assertEqual(result["state"], "archived")
        self.assertEqual(result["delivery"], "unknown")
        self.assertEqual(result["acceptance"], "unknown")
        self.assertTrue(result["acceptance_errors"])
        with self.assertRaises(WorkspaceError):
            status(self.root, root=".", explicit=archived, context="spec-other")

    def test_archived_evidence_must_validate(self):
        from scripts.api import status

        path, _ = self.record("01")
        archived = self.root / "archive" / self.feature.name
        archived.parent.mkdir()
        self.feature.rename(archived)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(status(self.root, root=".", explicit=archived)["delivery"], "completed")
            (archived / "issues" / path.name).unlink()
            self.assertEqual(status(self.root, root=".", explicit=archived)["delivery"], "unknown")

    def test_direct_requires_positive_evidence_and_no_ticket_history(self):
        from scripts.api import acceptance_errors, requirements_digest, status

        self.issues.rmdir()
        context = dict(version="abc", dirty="clean", environment="mac", commands="pytest",
                       published_issues=[], no_tickets="批准直接实现", inputs="example", scope="rename",
                       verifier="main", verified=True)
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        self.assertTrue(acceptance_errors(self.feature, context=context))
        record = dict(context, format_version=1, requirements=requirements_digest(self.feature),
                      verdict="pass", standards="pass", behavior="pass", results=["rename rejected"])
        self.write(report, record)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
            before = snapshot(self.root)
            self.assertEqual(status(self.root, root=".")["acceptance"], "completed")
            self.assertEqual(snapshot(self.root), before)
        for field in ("no_tickets", "verified", "scope", "inputs", "verifier"):
            self.assertTrue(acceptance_errors(self.feature, context={
                k: v for k, v in context.items() if k != field}), field)
        self.write(report, dict(record, results=[]))
        self.assertTrue(acceptance_errors(self.feature, context=context))
        self.write(report, record)
        (self.feature / "spec.md").write_text("changed")
        self.assertTrue(acceptance_errors(self.feature, context=context))
        (self.feature / "spec.md").write_text("# Parent")
        self.issues.mkdir()
        self.ticket("01").unlink()
        self.assertTrue(acceptance_errors(self.feature, context=context))
        self.issues.rmdir()
        (self.feature / "state.yaml").write_text("issue: '01'")
        self.assertTrue(acceptance_errors(self.feature, context=context))

    def test_no_artifact_delivery_is_read_only(self):
        from scripts.api import acceptance_errors

        context = dict(workspace=str(self.root), version="abc", dirty="clean", environment="mac",
                       commands="pytest", published_issues=[], no_tickets="直接实现", verified=True,
                       inputs="example", scope="rename", verifier="main")
        record = dict(context, format_version=1, verdict="pass", standards="pass",
                      behavior="pass", results=["rename rejected"])
        before = snapshot(self.root)
        self.assertFalse(acceptance_errors(None, context=dict(context, direct=record)))
        self.assertTrue(acceptance_errors(None, context=context))
        self.assertTrue(acceptance_errors(None, context=dict(context, direct=dict(record, format_version=True))))
        self.assertTrue(acceptance_errors(None, context=dict(context, direct=record,
                                                            published_issues=["01"])))
        self.assertEqual(snapshot(self.root), before)

    def test_claim_without_lease_requires_manual_review(self):
        from scripts.api import status

        self.ticket("01", status="claimed", extra=test_tickets.Tickets.sample)
        result = status(self.root, root=".")
        self.assertEqual(result["session"], "unoccupied")
        self.assertEqual(result["next"], "reconcile")
        self.assertIn({"issue": "01", "expected": "occupied", "actual": "unoccupied"},
                      result["discrepancies"])

    def test_manual_session_is_visible_without_granting_access(self):
        from scripts.api import status

        self.ticket("01")
        owner = dict(feature=str(self.feature), workspace=str(self.root), run="r",
                     started_at="now", mode="dispatch", proof="0" * 64,
                     session=dict(machine="local", host="editor", thread="one"))
        (self.feature / ".sdd-owner").write_text(json.dumps(owner))
        (self.root / ".sdd-writer").write_text(json.dumps(owner))
        result = status(self.root, root=".")
        self.assertEqual(result["session"], "manual")
        self.assertEqual(result["next"], "manual")

    def test_cli_status_and_check_match_read_only_api(self):
        import subprocess
        import sys
        from scripts.api import status

        self.ticket("01")
        before = snapshot(self.root)
        expected = status(self.root, explicit=self.feature)
        for action in ("status", "check"):
            output = subprocess.check_output(
                [sys.executable, "-B", test_tickets.CLI, action, self.feature])
            self.assertEqual(json.loads(output), expected)
        self.assertEqual(snapshot(self.root), before)
