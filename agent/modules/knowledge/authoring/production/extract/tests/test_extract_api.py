"""Extract tests: three ingest forms, segmentation, strategies, gap reporting."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.production import extract as ex  # noqa: E402


class ExtractApiTests(unittest.TestCase):
    def test_ingest_inline_file_and_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text("# A\n\n正文\n", encoding="utf-8")
            docs = ex.ingest(["内联文本", root / "a.md", root])
            self.assertEqual(len(docs), 3)
            self.assertTrue(all(d.text for d in docs))

    def test_segment_and_extract_strategies(self):
        doc = ex.SourceDocument("s1", "a.md", "# 支付\n退款流程说明\n# 订单\n下单流程\n")
        plan = ex.extract([doc], ["支付", "退款"], strategy="keyword")
        self.assertEqual(len(plan.candidates), 1)
        self.assertIn("退款", plan.candidates[0].text)
        self.assertEqual(plan.gaps, ())
        semantic = ex.extract([doc], ["支付"], strategy="semantic")
        self.assertEqual([c.key for c in semantic.candidates], [plan.candidates[0].key.split("#")[0] + "#0"])
        hybrid = ex.extract([doc], ["支付"], strategy="hybrid")
        self.assertTrue(hybrid.candidates)
        with self.assertRaises(ex.ExtractError):
            ex.extract([doc], ["支付"], strategy="bogus")
        with self.assertRaises(ex.ExtractError):
            ex.extract([doc], [])

    def test_unrelated_candidates_are_retained(self):
        existing = [{"key": "a", "text": "one"}, {"key": "b", "text": "two"}]
        kept = ex.retain_unrelated(existing, [{"key": "a", "text": "one-updated"}])
        self.assertEqual([item["key"] for item in kept], ["b"])

    def test_empty_source_reports_gap(self):
        plan = ex.extract([ex.SourceDocument("s", "empty.md", "   ")], ["支付"])
        self.assertTrue(any("空来源" in gap for gap in plan.gaps))


if __name__ == "__main__":
    unittest.main()
