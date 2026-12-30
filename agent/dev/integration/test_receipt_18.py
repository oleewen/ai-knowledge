"""B32 / I03 双包裹走查。时限与凭据都是合成输入，实际政策和运行证据 UNVERIFIED。"""
from datetime import datetime, timedelta
from pathlib import Path
import unittest

import yaml

from examples.ecommerce.receipt_18 import signoff_snapshot, trade_snapshot, walk_receipt
from modules.knowledge.ontology.model.src.definitions import preview


ORDER = dict(order="O1", expected=["A", "B"], window=timedelta(hours=24))
instant = datetime.fromisoformat
A = dict(order="O1", parcel_id="A", message_id="M1",
         receipt=dict(occurred_at="2026-05-01T10:00:00+08:00", confirmed_at="2026-05-01T10:05:00+08:00"))
B = dict(order="O1", parcel_id="B", message_id="M4",
         receipt=dict(occurred_at="2026-05-01T12:00:00+08:00", confirmed_at="2026-05-01T12:10:00+08:00"))
NOTICE = dict(order="O1", parcel_id="B", message_id="M3", delivered_at="2026-05-01T12:05:00+08:00")


class ReceiptJourney(unittest.TestCase):
    def test_repeat_and_notification_cannot_stand_in_for_missing_parcel(self):
        reports = [A, dict(A, message_id="M2"), NOTICE, dict(A, parcel_id="C"),
                   dict(A, order="O2", parcel_id="B")]
        result = walk_receipt(ORDER, reports, at=instant("2026-05-03T10:00:00+08:00"))
        self.assertEqual(["A"], result["received"])
        self.assertIsNone(result["purchase_ended_at"])
        self.assertIsNone(result["deadline"])

    def test_reports_cannot_define_the_required_set_when_it_is_missing(self):
        now = instant("2026-05-03T10:00:00+08:00")
        result = walk_receipt(dict(ORDER, expected=[]), [A, B], at=now, verified_at=now)
        self.assertEqual([], result["received"])
        self.assertIsNone(result["deadline"])
        self.assertIsNone(result["completed_at"])

    def test_purchase_ends_at_last_required_signoff_even_when_first_signoff_arrives_last(self):
        late_a = dict(A, receipt=dict(A["receipt"], confirmed_at="2026-05-02T15:00:00+08:00"))
        extra = dict(B, parcel_id="C", receipt=dict(occurred_at="2026-05-02T13:00:00+08:00",
                                                   confirmed_at="2026-05-02T13:01:00+08:00"))
        reports = [B, extra, late_a, dict(B, message_id="M5")]
        before = walk_receipt(ORDER, reports, at=instant("2026-05-02T14:59:59+08:00"))
        self.assertEqual(["B"], before["received"])
        self.assertIsNone(before["deadline"])
        result = walk_receipt(ORDER, reports, at=instant("2026-05-02T15:00:00+08:00"))
        self.assertEqual(["A", "B"], result["received"])
        self.assertEqual(instant("2026-05-01T12:00:00+08:00"), result["purchase_ended_at"])
        self.assertEqual(instant("2026-05-02T12:00:00+08:00"), result["deadline"])

    def test_expiry_only_opens_verification(self):
        before = walk_receipt(ORDER, [A, B], at=instant("2026-05-02T11:59:59+08:00"))
        self.assertFalse(before["verification_due"])
        self.assertIsNone(before["completed_at"])
        expired = walk_receipt(ORDER, [A, B], at=instant("2026-05-02T12:00:00+08:00"))
        self.assertTrue(expired["verification_due"])
        self.assertIsNone(expired["completed_at"])

    def test_buyer_confirmation_triggers_check_but_does_not_supply_signoff_or_completion(self):
        buyer = instant("2026-05-01T13:00:00+08:00")
        now = instant("2026-05-01T13:10:00+08:00")
        for reports in ([A, NOTICE], [A, B]):
            result = walk_receipt(ORDER, reports, at=now, buyer_confirmed_at=buyer)
            self.assertTrue(result["verification_due"])
            self.assertIsNone(result["completed_at"])
        checked = walk_receipt(ORDER, [A, B], at=now, buyer_confirmed_at=buyer,
                               verified_at=instant("2026-05-01T13:04:00+08:00"))
        self.assertEqual(instant("2026-05-01T13:04:00+08:00"), checked["completed_at"])

    def test_late_evidence_cannot_backdate_completion_to_signoff_or_expiry(self):
        late_b = dict(B, receipt=dict(B["receipt"], confirmed_at="2026-05-03T08:00:00+08:00"))
        reports = [A, NOTICE, late_b]
        now = instant("2026-05-03T09:00:00+08:00")
        for invalid in (None, "2026-05-01T12:00:00+08:00", "2026-05-02T12:00:00+08:00",
                        "2026-05-03T07:59:59+08:00", "2026-05-03T10:00:00+08:00"):
            with self.subTest(verified_at=invalid):
                result = walk_receipt(ORDER, reports, at=now, verified_at=instant(invalid) if invalid else None)
                self.assertIsNone(result["completed_at"])
                self.assertTrue(result["verification_due"])
        checked = walk_receipt(ORDER, reports, at=now, verified_at=instant("2026-05-03T08:27:00+08:00"))
        self.assertEqual(instant("2026-05-02T12:00:00+08:00"), checked["deadline"])
        self.assertEqual(instant("2026-05-03T08:27:00+08:00"), checked["completed_at"])
        self.assertFalse(checked["verification_due"])

    def test_one_business_fact_per_parcel_and_conflicting_replays_fail_closed(self):
        now = instant("2026-05-02T12:00:00+08:00")
        result = walk_receipt(ORDER, [A, dict(A, message_id="M2"), NOTICE, B], at=now)
        self.assertEqual({"O1/A", "O1/B"}, set(result["signoffs"]))
        self.assertEqual(["M1", "M2"], result["signoffs"]["O1/A"]["message_ids"])
        self.assertEqual(["M4"], result["signoffs"]["O1/B"]["message_ids"])
        conflict = dict(A, message_id="M6", receipt=dict(A["receipt"], occurred_at="2026-05-01T09:00:00+08:00"))
        with self.assertRaisesRegex(ValueError, "BE-SIGNED.*冲突"):
            walk_receipt(ORDER, [A, B, conflict], at=now)


class ReceiptTrace(unittest.TestCase):
    def test_purchase_outcome_and_trade_fact_have_different_evidence(self):
        root = Path(__file__).resolve().parents[3]
        stream = root / "enterprise/knowledge/business/VS/VS-PURCHASE.md"
        self.assertEqual("买家签收", yaml.safe_load(stream.read_text("utf-8").split("---", 2)[1])["ontology"]["outcome"])
        now = instant("2026-05-02T13:00:00+08:00")
        pending = walk_receipt(ORDER, [A, B], at=now)
        self.assertIsNotNone(pending["purchase_ended_at"])
        self.assertEqual({}, preview(trade_snapshot(ORDER, pending))["BE-COMPLETED"]["facts"])
        result = walk_receipt(ORDER, [A, B], at=now, verified_at=instant("2026-05-02T12:30:00+08:00"))
        graph = preview(trade_snapshot(ORDER, result))
        fact = graph["BE-COMPLETED"]["facts"]["O1"]
        self.assertEqual("2026-05-02T12:30:00+08:00", fact["occurred_at"])
        self.assertEqual("2026-05-02T12:30:00+08:00", fact["confirmed_at"])
        self.assertIn(("belongs_to", "BS-EXAMPLE"), graph["BE-COMPLETED"]["edges"])

    def test_four_layer_reverse_lookup_stops_at_visibility_boundary(self):
        now = instant("2026-05-02T13:00:00+08:00")
        snapshot = trade_snapshot(ORDER, walk_receipt(ORDER, [A, B], at=now, verified_at=now))
        graph = preview(snapshot)
        for source, verb, target in (
            ("BE-COMPLETED", "belongs_to", "BS-EXAMPLE"),
            ("EVT-COMPLETED", "direct", "BE-COMPLETED"),
            ("EVT-COMPLETED", "belongs_to", "SYS-ORDER"),
            ("APP-ORDER", "belongs_to", "SYS-ORDER"),
            ("DS-ROW", "belongs_to", "APP-ORDER"),
            ("DS-ROW", "carries", "ENT-ORDER"),
            ("ENT-ORDER", "aggregate", "AGG-ORDER"),
            ("AGG-ORDER", "object", "BO-ORDER"),
            ("BO-ORDER", "belongs_to", "BS-EXAMPLE"),
        ):
            self.assertIn((verb, target), graph[source]["edges"])
            self.assertIn((verb, source), graph[target]["incoming"])
        partial = preview(dict(snapshot, visible=["BS-EXAMPLE", "BE-COMPLETED"]))
        self.assertNotIn("EVT-COMPLETED", str(partial))
        self.assertNotIn("DS-ROW", str(partial))
        signed = signoff_snapshot([A, B])
        logistics = preview(signed)
        self.assertIn(("belongs_to", "BS-LOGISTICS"), logistics["BE-SIGNED"]["edges"])
        self.assertIn(("handles", "BP-VERIFY-PARCELS"), logistics["BE-SIGNED"]["incoming"])
        self.assertIn(("belongs_to", "BS-FULFILLMENT"), logistics["BP-VERIFY-PARCELS"]["edges"])
        restricted = preview(dict(signed, visible=["BS-FULFILLMENT", "BP-VERIFY-PARCELS"]))
        self.assertEqual([], restricted["BP-VERIFY-PARCELS"]["consumptions"])
        self.assertNotIn("O1/A", str(restricted))
