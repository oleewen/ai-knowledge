"""Handoff tests: immutable plan id, pending-sync idempotency, publish gate."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.authoring import handoff as h  # noqa: E402


def _pending(**overrides):
    record = {
        "entity_id": "MS-PAY",
        "chapter_anchor": "knowledge/application/architecture.md#支付",
        "fields": ["maps_to"],
        "old": {"maps_to": "AGG-A"},
        "target": {"maps_to": "AGG-B"},
        "basis": "source:overview/payment.md#支付",
        "chapter": "knowledge/application/architecture.md",
        "entity": "knowledge/application/MS-PAY.md",
        "affected_refs": ["knowledge/application/API-refund.md"],
        "next_action": "kn-build 更新 MS-PAY 与引用",
        "acceptance": "章节、实体、引用核验通过",
    }
    record.update(overrides)
    return record


class HandoffApiTests(unittest.TestCase):
    def test_plan_id_is_deterministic(self):
        a = h.ChangePlan("repo", "link", ("docs",), (("a", "h"),), ({"op": "x"},), ("pre",), ("acc",))
        b = h.ChangePlan("repo", "link", ("docs",), (("a", "h"),), ({"op": "x"},), ("pre",), ("acc",))
        self.assertEqual(a.plan_id, b.plan_id)
        self.assertTrue(a.plan_id.startswith("plan-"))
        self.assertTrue(h.baseline_matches({"a": "h"}, {"a": "h"}))
        self.assertFalse(h.baseline_matches({"a": "h"}, {"a": "other"}))

    def test_persist_and_load_plan_rejects_fabricated_id(self):
        plan = h.ChangePlan("repo", "archive", ("ch.md",), (("ch.md", "abc"),), ({"op": "write"},), ("pre",), ("acc",))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = h.persist_plan(root, plan)
            self.assertTrue(path.is_file())
            loaded = h.load_plan(root, plan.plan_id)
            self.assertEqual(loaded.plan_id, plan.plan_id)
            self.assertEqual(loaded.baseline, plan.baseline)
            with self.assertRaises(h.HandoffError):
                h.load_plan(root, "plan-fabricated")
            with self.assertRaises(h.HandoffError):
                h.load_plan(root, "x")

    def test_pending_idempotent_and_publish_gate(self):
        records: list[dict] = []
        h.register_pending_sync(records, _pending())
        h.register_pending_sync(records, _pending())
        self.assertEqual(len(records), 1)
        self.assertEqual(h.pending_fields_for_entity(records, "MS-PAY"), ["maps_to"])
        self.assertEqual(h.publish_blockers(records, scope_entities=["MS-OTHER"]), [])
        with self.assertRaises(h.ProductionError):
            h.validate_publication(records, entity_scope=["MS-PAY"])
        still = h.close_pending_sync(records, entity_id="MS-PAY",
                                     chapter_anchor="knowledge/application/architecture.md#支付",
                                     verified_fields=["maps_to"], verified_references=False)
        self.assertEqual(len(still), 1)
        closed = h.close_pending_sync(still, entity_id="MS-PAY",
                                      chapter_anchor="knowledge/application/architecture.md#支付",
                                      verified_fields=["maps_to"], verified_references=True)
        h.validate_publication(closed, entity_scope=["MS-PAY"])


if __name__ == "__main__":
    unittest.main()
