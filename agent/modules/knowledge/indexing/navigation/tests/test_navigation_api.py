"""Navigation package tests: pure render, expected set, block boundaries, idempotency."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.indexing import navigation  # noqa: E402

ENTITY = (
    "---\ntype: API Endpoint\ntitle: 示例接口\ndescription: d\ntags: [application, API]\n"
    "timestamp: '2026-10-22T00:00:00+08:00'\nid: API-DEMO\nperspective: application\n"
    "hierarchy: API\nlayer_scope: application\n---\n"
    "<!-- markdownlint-disable-next-line MD025 -->\n# 示例\n\n## 关系\n\n## 跨视角\n\n## 详细说明\n\nbody\n"
)

GUIDE = (
    "# Guide\n\n## 三、知识视角\n\n### 3.1 视角入口\n\n### 3.2 实体导航\n\nold\n\n"
    "### 3.3 维护边界\n\nKEEP\n\n## 四、领域架构\n\nTAIL\n"
)


class NavigationApiTests(unittest.TestCase):
    def test_select_template_by_target_kind(self):
        ordinary = navigation.select_index_template("ordinary")
        root = navigation.select_index_template("root")
        layer = navigation.select_index_template("application")
        self.assertTrue(ordinary.is_file())
        self.assertTrue(root.is_file())
        self.assertTrue(layer.is_file())
        self.assertNotEqual(ordinary, layer)
        with self.assertRaises(ValueError):
            navigation.select_index_template("ontology")

    def test_preserve_entity_block_when_updating_map(self):
        existing = (
            "# Guide\n\n## 三、知识视角\n\n### 3.2 实体导航\n\n"
            "<!-- docs-build:entity-index:begin -->\nKEEP-ENTITY\n"
            "<!-- docs-build:entity-index:end -->\n\n### 3.3 维护边界\n\nHUMAN\n"
        )
        updated = navigation.preserve_entity_block(existing, "# New map\n\nbody\n")
        self.assertIn("KEEP-ENTITY", updated)
        self.assertIn("docs-build:entity-index:begin", updated)
        self.assertIn("HUMAN", updated)
        self.assertIn("### 3.3 维护边界", updated)
        self.assertNotEqual(updated.strip(), "# New map\n\nbody")

    def test_preserve_patches_declared_blocks_from_body(self):
        existing = (
            "# Guide\n\n## 三、知识视角\n\n### 3.2 实体导航\n\n"
            "<!-- docs-build:entity-index:begin -->\nKEEP-ENTITY\n"
            "<!-- docs-build:entity-index:end -->\n\n"
            "<!-- docs-indexing:begin -->\nOLD-RUNTIME\n<!-- docs-indexing:end -->\n\n"
            "HUMAN\n"
        )
        incoming = (
            "# New map\n\n## 三、知识视角\n\n### 3.2 实体导航\n\n"
            "<!-- docs-build:entity-index:begin -->\nNEW-ENTITY\n"
            "<!-- docs-build:entity-index:end -->\n\n"
            "<!-- docs-indexing:begin -->\nNEW-RUNTIME\n<!-- docs-indexing:end -->\n"
        )
        updated = navigation.preserve_entity_block(existing, incoming)
        self.assertIn("NEW-ENTITY", updated)
        self.assertIn("NEW-RUNTIME", updated)
        self.assertNotIn("KEEP-ENTITY", updated)
        self.assertNotIn("OLD-RUNTIME", updated)
        self.assertIn("HUMAN", updated)
        self.assertIn("### 3.2 实体导航", updated)

    def _doc(self, tmp: Path) -> Path:
        doc = tmp / "docs"
        (doc / "knowledge" / "application").mkdir(parents=True)
        (doc / "knowledge" / "application" / "API-DEMO.md").write_text(ENTITY, encoding="utf-8")
        (doc / "knowledge" / "application" / "README.md").write_text("# nav\n", encoding="utf-8")
        return doc

    def test_formal_navigation_rejects_hidden_draft_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._doc(Path(tmp))
            page = doc / "knowledge" / "application" / "API-DEMO.md"
            page.write_text(ENTITY + "[草稿](../../.drafts/feature-x/spec.md)")
            with self.assertRaisesRegex(ValueError, "隐藏目录"):
                navigation.load_entity_navigation_rows(doc)

    def test_public_links_in_hidden_worktree_are_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._doc(Path(tmp) / ".worktrees")
            page = doc / "knowledge" / "application" / "API-DEMO.md"
            page.write_text(ENTITY + "[说明](../README.md) [外链](https://example.org/.docs/x)")
            self.assertEqual(1, len(navigation.load_entity_navigation_rows(doc)))

    def test_fenced_draft_example_is_not_a_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._doc(Path(tmp))
            page = doc / "knowledge" / "application" / "API-DEMO.md"
            page.write_text(ENTITY + "\n~~~md\n[草稿](../../.drafts/example.md)\n~~~\n")
            self.assertEqual(1, len(navigation.load_entity_navigation_rows(doc)))

    def test_stage_symlink_is_not_formal_knowledge(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._doc(Path(tmp))
            stage = doc / ".drafts" / "draft.md"
            stage.parent.mkdir()
            stage.write_text(ENTITY.replace("API-DEMO", "API-DRAFT"))
            (doc / "knowledge" / "application" / "draft.md").symlink_to(stage)
            rows = navigation.load_entity_navigation_rows(doc)
            self.assertEqual(["API-DEMO"], [r["id"] for r in rows])

    def test_render_reads_archived_entities_sorted(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._doc(Path(tmp))
            rows = navigation.load_entity_navigation_rows(doc)
            self.assertEqual([row["id"] for row in rows], ["API-DEMO"])
            block = navigation.render_entity_index_block(doc, "application")
            self.assertTrue(block.startswith(navigation.ENTITY_BEGIN))
            self.assertIn("API-DEMO", block)
            self.assertIn("| id | 名称 |", block)

    def test_patch_replaces_only_navigation_section(self):
        block = "<!-- docs-build:entity-index:begin -->\nnew\n<!-- docs-build:entity-index:end -->\n"
        updated = navigation.patch_index_guide(GUIDE, block)
        self.assertIn("new", updated)
        self.assertIn("### 3.3 维护边界\n\nKEEP", updated)
        self.assertIn("## 四、领域架构\n\nTAIL", updated)
        self.assertNotIn("\nold\n", updated)
        # Idempotent
        self.assertEqual(navigation.patch_index_guide(updated, block), updated)

    def test_cross_chapter_block_is_rejected(self):
        block = "<!-- docs-build:entity-index:begin -->\nnew\n<!-- docs-build:entity-index:end -->\n"
        broken = GUIDE.replace("old", navigation.ENTITY_BEGIN) + navigation.ENTITY_END
        with self.assertRaises(ValueError):
            navigation.patch_index_guide(broken, block)

    def test_unclosed_fence_blocks_patch(self):
        block = "<!-- docs-build:entity-index:begin -->\nnew\n<!-- docs-build:entity-index:end -->\n"
        with self.assertRaises(ValueError):
            navigation.patch_index_guide(GUIDE + "```\n", block)

    def test_unknown_layer_rejected(self):
        with self.assertRaises(ValueError):
            navigation.scope_note("bogus")


if __name__ == "__main__":
    unittest.main()
