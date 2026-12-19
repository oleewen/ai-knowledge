"""Tag tests: user selection, third-column protection, retrieval-only semantics."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.maintenance import tag  # noqa: E402


class TagApiTests(unittest.TestCase):
    def test_candidates_and_user_selection(self):
        corpus = ["支付 订单 对账 流程", "支付 退款"]
        cands = tag.discover_candidates(corpus, ["支付"], top_n=10)
        self.assertTrue(any(c.term == "订单" for c in cands))
        with self.assertRaises(tag.TagError):
            tag.select_keywords(cands, selected=[])
        with self.assertRaises(tag.TagError):
            tag.select_keywords(cands, selected=["不存在的词"])
        chosen = tag.select_keywords(cands, selected=["订单", "退款"])
        self.assertEqual(chosen, ("订单", "退款"))

    def test_appendices_update_preserves_third_column_and_human_text(self):
        original = (
            "# Overview\n\n| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
            "| 支付 | 支持退款 | [A] |\n\n## 人工说明\n\nKEEP\n"
        )
        block = tag.render_vocabulary_block(tag.Vocabulary(("支付", "退款")))
        updated = tag.apply_tag_update(original, appendices=block)
        self.assertIn("KEEP", updated)
        self.assertIn("[A]", updated)
        self.assertTrue(tag.third_column_intact(original, updated))
        # idempotent second apply
        again = tag.apply_tag_update(updated, appendices=block)
        self.assertEqual(again, updated)

    def test_malformed_managed_markers_rejected(self):
        original = "# Guide\n\n" + tag.MARKER_BEGIN + "\n"
        with self.assertRaises(tag.TagError):
            tag.apply_tag_update(original, appendices="x")

    def test_excerpt_section_updated_without_touching_others(self):
        original = "# G\n\n## 架构摘录\n\nold table\n\n## 其他\n\nKEEP\n"
        updated = tag.apply_tag_update(original, excerpt="| 项 | 值 |\n| --- | --- |\n| a | b |")
        self.assertIn("| a | b |", updated)
        self.assertIn("## 其他\n\nKEEP", updated)
        with self.assertRaises(tag.TagError):
            tag.apply_tag_update("# G\n", excerpt="x")

    def test_core_domain_reexport(self):
        self.assertTrue(hasattr(tag.core, "collect_candidates"))
        self.assertTrue(hasattr(tag.core, "phase2"))


if __name__ == "__main__":
    unittest.main()
