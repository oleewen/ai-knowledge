import json
import os
import unittest
from unittest.mock import patch

import test_tickets
from test_workspace import snapshot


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

    def test_claim_without_lease_requires_manual_review(self):
        from scripts.api import status

        self.ticket("01", status="claimed", extra=test_tickets.Tickets.sample)
        result = status(self.root, root=".")
        self.assertEqual(result["session"], "unoccupied")
        self.assertEqual(result["next"], "reconcile")
        self.assertIn({"issue": "01", "expected": "occupied", "actual": "unoccupied"},
                      result["discrepancies"])
