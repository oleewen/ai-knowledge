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

    def test_append_exact_originals_only_at_link(self):
        text = ("# 序\r\n| 主标题 | 副标题 | 归档业务知识 |\r\n| --- | --- | --- |\r\n"
                "| 订单 | [创建](order.md#create) | — |\r\n"
                "| 订单 | [退款](order.md#refund) |  [A] 原路  |\r\n\r\n备注")
        key = "order.md#refund"
        updated, review = ov.append_entries(text, [(key, "[A] 原路"), (key, "[U] 部分"),
                                                   (key, "[D] 废止")])
        self.assertEqual(updated, text.replace("原路", "原路<br>[U] 部分<br>[D] 废止"))
        self.assertIn(key, review)
        for bad in ("订单", "missing", "order.md#other"):
            with self.assertRaises(ov.OverviewError):
                ov.append_entries(text, [(bad, "[A] 新")])
        with self.assertRaises(ov.OverviewError):
            ov.settle(ov.parse_table(text), [key], verified=True)

    def test_linked_table_cannot_be_downgraded_to_marker_only_rows(self):
        text = ("| 主标题 | 副标题 | 待归档 |\n| --- | --- | --- |\n"
                "| 订单 | [退款](order.md#refund) | [A] 原路<br>[U] 部分 |\n")
        table = ov.parse_table(text)
        with self.assertRaises(ov.OverviewError):
            ov.render_table(table)
        with self.assertRaises(ov.OverviewError):
            ov.merge_delta(table.items, [ov.OverviewItem("order.md#refund", "文本", ("A",))])

    def test_equivalent_links_share_one_location_without_rewriting_links(self):
        header = "| 主标题 | 副标题 | 待归档 |\r\n| --- | --- | --- |\r\n"
        row = "| 支付 | [退款](c.md#退款) |  [A] 原路  |\r\n"
        for alias in ("./c.md#退款", "sub/../c.md#退款", "c.md#%E9%80%80%E6%AC%BE"):
            with self.subTest(alias=alias):
                disk = header + row.replace("c.md#退款", alias)
                with self.assertRaises(ov.OverviewError):
                    ov.remove_entries(disk + row, "c.md#退款", ["[A] 原路"])
                self.assertEqual(ov.remove_entries(disk, "c.md#退款", ["[A] 原路"]),
                                 disk.replace("[A] 原路", "—"))
                self.assertEqual(ov.project_snapshot(header + row, disk, alias, ["[A] 原路"]),
                                 header + row)

    def test_encoded_extension_preserves_source_and_rejects_duplicate_location(self):
        header = "| 主标题 | 副标题 | 待归档 |\n| --- | --- | --- |\n"
        key = "c.md#refund"
        encoded = "c%2Emd#refund"
        row = "| 支付 | [退款](c.md#refund) | [A] 原路 |\n"
        single = header + row.replace(key, encoded)
        duplicate = single + row
        selected = ["[A] 原路"]
        for operation, args in (
            (ov.target, (duplicate, key)),
            (ov.project_snapshot, (None, duplicate, key, selected)),
            (ov.remove_entries, (duplicate, key, selected)),
        ):
            with self.subTest(operation=operation.__name__), self.assertRaises(ov.OverviewError):
                operation(*args)
        self.assertEqual(ov.target(single, key).key, encoded)
        self.assertEqual(ov.project_snapshot(None, single, key, selected), single)
        self.assertEqual(ov.remove_entries(single, key, selected), single.replace("[A] 原路", "—"))
        with self.assertRaises(ov.OverviewError):
            ov.target(single.replace(encoded, "c%252Emd#refund"), key)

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

    def test_read_vocabulary_without_tag_package(self):
        text = (
            "# Overview\n\n### 文档关键词\n```yaml\nkeywords:\n  - 支付\n  - 退款\n"
            "ignores:\n  - 流程\n```\n"
        )
        vocab = ov.read_vocabulary(text)
        self.assertEqual(vocab["keywords"], ("支付", "退款"))
        self.assertEqual(vocab["ignores"], ("流程",))
        empty = ov.read_vocabulary("# Overview\n")
        self.assertEqual(empty["keywords"], ())

    def test_replace_table_keeps_trailing_human_text(self):
        original = (
            "# Overview\n\n| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
            "| 库存 | 预留 |  |\n\n## 人工说明\n\nKEEP\n"
        )
        table = ov.parse_table(original)
        updated = ov.replace_table(original, table)
        self.assertIn("KEEP", updated)
        self.assertIn("## 人工说明", updated)
        self.assertIn("| 库存 | 预留 |", updated)

    def test_vocabulary_regex_is_owned_here(self):
        from modules.knowledge.authoring.maintenance.tag import core as tag_core

        self.assertIs(tag_core.KEYWORD_BLOCK_RE, ov.KEYWORD_BLOCK_RE)


if __name__ == "__main__":
    unittest.main()
