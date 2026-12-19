"""Overview tests: table roundtrip, delta marks, unmentioned not deleted, settlement."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.authoring import overview as ov  # noqa: E402


class OverviewApiTests(unittest.TestCase):
    def setUp(self):
        self.table = ov.OverviewTable([
            ov.OverviewItem("支付", "支持退款", ("A",)),
            ov.OverviewItem("订单", "创建订单", ("U",)),
            ov.OverviewItem("库存", "预留库存", ()),
        ])

    def test_roundtrip(self):
        text = ov.render_table(self.table)
        parsed = ov.parse_table(text)
        self.assertEqual([i.key for i in parsed.items], ["支付", "订单", "库存"])
        self.assertEqual(parsed.items[0].delta, ("A",))
        self.assertEqual(parsed.items[2].delta, ())

    def test_merge_keeps_unmentioned(self):
        incoming = [ov.OverviewItem("支付", "支持退款与对账", ("U",))]
        merged = ov.merge_delta(self.table.items, incoming)
        keys = [i.key for i in merged.items]
        self.assertIn("订单", keys)
        self.assertIn("库存", keys)
        pay = merged.by_key()["支付"]
        self.assertEqual(pay.delta, ("A", "U"))
        with self.assertRaises(ov.OverviewError):
            ov.merge_delta([], [ov.OverviewItem("x", "y", ())])

    def test_settle_only_verified_keys(self):
        with self.assertRaises(ov.OverviewError):
            ov.settle(self.table, ["支付"], verified=False)
        settled = ov.settle(self.table, ["支付"], verified=True)
        self.assertEqual(settled.by_key()["支付"].delta, ())
        self.assertTrue(settled.by_key()["支付"].settled)
        self.assertEqual(ov.unsettled(settled), ("订单",))

    def test_third_column_only_holds_pending_marks(self):
        text = ov.render_table(ov.OverviewTable([ov.OverviewItem("k", "v", ("A",))]))
        data_row = text.splitlines()[2]
        third = data_row.split("|")[3].strip()
        self.assertEqual(third, "[A]")


if __name__ == "__main__":
    unittest.main()
