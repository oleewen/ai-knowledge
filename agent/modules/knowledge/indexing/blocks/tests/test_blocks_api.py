"""Blocks package tests: managed span, 3.2/3.3 boundaries, idempotency, byte fidelity."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.indexing import blocks  # noqa: E402

GUIDE = (
    "# Guide\n\n## 三、知识视角\n\n### 3.1 视角入口\n\n### 3.2 实体导航\n\nold\n\n"
    "### 3.3 维护边界\n\nKEEP\n\n## 四、领域架构\n\nTAIL\n"
)
BLOCK = "<!-- docs-build:entity-index:begin -->\nnew\n<!-- docs-build:entity-index:end -->\n"


class BlocksApiTests(unittest.TestCase):
    def test_unmarked_section_replaces_only_32_body(self):
        updated = blocks.update_block(GUIDE, BLOCK)
        self.assertIn("new", updated)
        self.assertIn("### 3.3 维护边界\n\nKEEP", updated)
        self.assertIn("### 3.1 视角入口", updated)
        self.assertIn("## 四、领域架构\n\nTAIL", updated)
        self.assertNotIn("\nold\n", updated)
        self.assertEqual(blocks.update_block(updated, BLOCK), updated)

    def test_marked_block_span_and_idempotent(self):
        text = GUIDE.replace("old", BLOCK.rstrip())
        span = blocks.entity_block_span(text)
        self.assertIsNotNone(span)
        updated = blocks.update_block(text, BLOCK.replace("new", "UP"))
        self.assertIn("UP", updated)
        self.assertEqual(blocks.update_block(updated, BLOCK.replace("new", "UP")), updated)

    def test_malformed_markers_rejected_without_mutation(self):
        for bad in (
            GUIDE.replace("old", blocks.ENTITY_BEGIN),
            GUIDE.replace("old", blocks.ENTITY_END),
            GUIDE.replace("old", blocks.ENTITY_BEGIN + "\n" + blocks.ENTITY_BEGIN),
            GUIDE.replace("old", blocks.ENTITY_END) + "\n" + blocks.ENTITY_BEGIN,
        ):
            with self.assertRaises(ValueError):
                blocks.update_block(bad, BLOCK)

    def test_cross_chapter_marker_rejected(self):
        broken = GUIDE.replace("old", blocks.ENTITY_BEGIN) + blocks.ENTITY_END
        with self.assertRaises(ValueError):
            blocks.entity_block_span(broken)

    def test_unclosed_fence_rejects_and_preserves_input(self):
        text = GUIDE + "```\n"
        with self.assertRaises(ValueError):
            blocks.markdown_body(text)
        self.assertTrue(text.endswith("```\n"))

    def test_crlf_preserved_outside_block(self):
        text = GUIDE.replace("\n", "\r\n")
        updated = blocks.update_block(text, BLOCK)
        self.assertIn("\r\n", updated)
        self.assertNotIn("\n\n", updated.replace("\r\n", ""))
        self.assertIn("### 3.3 维护边界\r\n\r\nKEEP", updated)

    def test_chapter_four_legacy(self):
        legacy = "# G\n\n## 四、领域模型\n\n### 4.5 视角导航\n\nold\n\n### 4.6 人工说明\n\nKEEP\n"
        start, end = blocks.chapter_four_bounds(legacy)
        self.assertLess(start, end)
        updated = blocks.update_block(legacy, BLOCK)
        self.assertIn("### 4.6 人工说明\n\nKEEP", updated)
        self.assertIn("new", updated)


if __name__ == "__main__":
    unittest.main()
