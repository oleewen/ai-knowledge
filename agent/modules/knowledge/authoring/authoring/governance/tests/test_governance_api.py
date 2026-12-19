"""Governance tests: source classification, conflict gate states, write permission."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.authoring import governance as g  # noqa: E402


class GovernanceApiTests(unittest.TestCase):
    def test_classify_source(self):
        self.assertEqual(g.classify_source({"status": "archived"}), "archived")
        self.assertEqual(g.classify_source({"status": "candidate", "entity": {"id": "A-1"}}), "candidate")
        missing = {"status": "candidate"}
        self.assertEqual(g.classify_source(missing), "blocked")
        self.assertIn("entity", missing["gaps"])

    def test_gate_requires_scope_snapshots_and_authorization_for_pass(self):
        no_auth = g.evaluate_gate(scan_scope={"HARD": ["x"]}, sources=[("s", "h")],
                                  targets=[("t", "h")], authorization="")
        self.assertEqual(no_auth.result, "UNVERIFIED")
        self.assertFalse(g.can_write(no_auth))
        self.assertEqual(
            g.evaluate_gate(scan_scope={"HARD": ["x"]}, sources=[("s", "h")],
                            targets=[("t", "h")], authorization="C").result,
            "PASS",
        )

    def test_open_conflict_blocks_write_and_closed_permits(self):
        open_conflict = g.Conflict("SEMANTIC", "OPEN", "def a != def b")
        rec = g.evaluate_gate(conflicts=[open_conflict], scan_scope={"SEMANTIC": ["def"]},
                              sources=[("s", "h")], targets=[("t", "h")], authorization="C")
        self.assertEqual(rec.result, "CONFLICT")
        self.assertFalse(g.can_write(rec))
        with self.assertRaises(g.GovernanceError):
            g.require_write(rec)
        closed = g.Conflict("SEMANTIC", "CLOSED", "def", "adjudicated")
        rec2 = g.evaluate_gate(conflicts=[closed], scan_scope={"SEMANTIC": ["def"]},
                               sources=[("s", "h")], targets=[("t", "h")], authorization="C")
        self.assertEqual(rec2.result, "PASS")
        self.assertTrue(g.can_write(rec2))

    def test_unreadable_or_changed_snapshot_is_unverified(self):
        base = dict(scan_scope={"HARD": ["x"]}, sources=[("s", "h")], targets=[("t", "h")], authorization="C")
        self.assertEqual(g.evaluate_gate(**base, unreadable_scope=["federation"]).result, "UNVERIFIED")
        self.assertEqual(g.evaluate_gate(**base, source_changed=True).result, "UNVERIFIED")
        self.assertEqual(g.evaluate_gate(**base, target_changed=True).result, "UNVERIFIED")

    def test_not_applicable_requires_diff_proof(self):
        with self.assertRaises(g.GovernanceError):
            g.evaluate_gate(non_fact_edit=True, diff_proof="", reason="typo")
        rec = g.evaluate_gate(non_fact_edit=True, diff_proof="--- a\n+++ b\n-a\n+b\n",
                              authorization="C", reason="typo")
        self.assertEqual(rec.result, "NOT_APPLICABLE")
        self.assertTrue(g.can_write(rec))

    def test_validate_persisted_record(self):
        rec = g.validate_gate_record({
            "result": "PASS",
            "scan_scope": {"HARD": ["x"], "SEMANTIC": [], "POSSIBLE": []},
            "conflicts": [{"level": "HARD", "status": "CLOSED", "item": "x"}],
            "resolution": "update_existing",
            "source_snapshots": [{"path": "s", "sha256": "0" * 64}],
            "target_snapshots": [{"path": "t", "sha256": "0" * 64}],
            "write_authorization": "C",
        })
        self.assertEqual(rec.result, "PASS")
        with self.assertRaises(g.GovernanceError):
            g.validate_gate_record({"result": "BOGUS"})


if __name__ == "__main__":
    unittest.main()
