"""Build tests: first entity, archived chapter selection, update guards, resume."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.production import build as b  # noqa: E402


class BuildApiTests(unittest.TestCase):
    def test_first_entity_allowed_from_selected_archived_chapter(self):
        plan = b.build_from_archived_chapter(
            "system/knowledge/business/chapters/overview.md", "#业务", selected=True)
        self.assertEqual(plan["mode"], "create")

    def test_rejects_unselected_or_non_chapter_or_unresolved_update(self):
        with self.assertRaises(b.ProductionError):
            b.build_from_archived_chapter("system/knowledge/overview/a.md", "#a", selected=True)
        with self.assertRaises(b.ProductionError):
            b.build_from_archived_chapter("system/knowledge/business/chapters/a.md", "#a", selected=False)
        with self.assertRaises(b.ProductionError):
            b.build_from_archived_chapter(
                "system/knowledge/business/chapters/a.md", "#a", existing_entity="APP-1",
                selected=True, conflicts_closed=False, authorized=True)
        with self.assertRaises(b.ProductionError):
            b.build_from_archived_chapter(
                "system/knowledge/business/chapters/a.md", "#a", existing_entity="APP-1",
                selected=True, conflicts_closed=True, authorized=False)

    def test_navigation_contribution_never_advances_scan_baseline(self):
        payload = b.navigation_contribution([{"id": "API-1"}], coverage="application")
        self.assertFalse(payload["advances_scan_baseline"])

    def test_delete_requires_dependency_check_and_authorization(self):
        with self.assertRaises(b.ProductionError):
            b.delete_requires_authorization(dependencies_verified=False, delete_authorized=True)
        with self.assertRaises(b.ProductionError):
            b.delete_requires_authorization(dependencies_verified=True, delete_authorized=False)
        b.delete_requires_authorization(dependencies_verified=True, delete_authorized=True)

    def test_failure_keeps_accepted_chapter_and_resumes_unfinished(self):
        state = b.BuildState(entity="APP-1", chapters=("ch.md",), entity_written=False)
        written = []
        closed = []
        b.resume_build(state, write_entity=lambda e: written.append(e), close_handoff=lambda e: closed.append(e))
        self.assertTrue(state.handoff_closed and state.entity_written)
        b.resume_build(state, write_entity=lambda e: written.append(e), close_handoff=lambda e: closed.append(e))
        self.assertEqual(written, ["APP-1"])
        self.assertEqual(closed, ["APP-1"])

    def test_apply_writes_entity_and_does_not_advance_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            guide = root / "INDEX-GUIDE.md"
            guide.write_text(
                "# Guide\n\n<!-- sdx-indexing:indexing_finished_ms=99 -->\n\n"
                "## 三、知识视角\n\n### 3.2 实体导航\n\nold\n\n### 3.3 维护边界\n\nKEEP\n",
                encoding="utf-8",
            )
            plan = b.preview_entity_write(
                root, "knowledge/application/API-PAY.md",
                content=(
                    "---\nid: API-PAY\ntitle: 支付\nhierarchy: API\n"
                    "perspective: application\nlayer_scope: application\n---\n# 支付\n"
                ),
                authorized=True, conflicts_closed=True, governance_pass=True,
            )
            self.assertFalse(entity.exists())
            written = b.apply_entity_write(root, plan, approve=plan["approval"])
            self.assertTrue(entity.is_file())
            self.assertIn("API-PAY", entity.read_text(encoding="utf-8"))
            self.assertFalse(written["advances_scan_baseline"])
            self.assertIn("indexing_finished_ms=99", guide.read_text(encoding="utf-8"))
            self.assertTrue(written.get("via_instance"))

    def test_apply_update_uses_instance_and_rejects_stale_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            original = (
                "---\nid: API-PAY\ntitle: 支付\nhierarchy: API\n"
                "perspective: application\nlayer_scope: application\n---\n# 支付\n"
            )
            entity.write_text(original, encoding="utf-8")
            plan = b.preview_entity_write(
                root, "knowledge/application/API-PAY.md",
                content=original + "\nmore\n",
                authorized=True, conflicts_closed=True, governance_pass=True,
            )
            entity.write_text(original + "\nstale\n", encoding="utf-8")
            with self.assertRaises(b.ProductionError):
                b.apply_entity_write(root, plan, approve=plan["approval"])
            self.assertIn("stale", entity.read_text(encoding="utf-8"))

    def test_delete_entity_requires_authorization_and_module_owns_unlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            entity.write_text("# 支付\n", encoding="utf-8")
            with self.assertRaises(b.ProductionError):
                b.delete_entity(
                    root, "knowledge/application/API-PAY.md",
                    dependencies_verified=True, delete_authorized=False,
                )
            self.assertTrue(entity.is_file())
            result = b.delete_entity(
                root, "knowledge/application/API-PAY.md",
                dependencies_verified=True, delete_authorized=True,
            )
            self.assertTrue(result["deleted"])
            self.assertFalse(entity.exists())

    def test_retract_and_delete_need_separate_authorization(self):
        with self.assertRaises(b.ProductionError):
            b.retract_requires_authorization(retract_authorized=False)
        b.retract_requires_authorization(retract_authorized=True)
        with self.assertRaises(b.ProductionError):
            b.delete_requires_authorization(dependencies_verified=True, delete_authorized=False)

    def test_retract_entity_changes_file_only_when_authorized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            original = (
                "---\nid: API-PAY\ntitle: 支付\nhierarchy: API\n"
                "perspective: application\nlayer_scope: application\n---\n# 支付\n"
            )
            entity.write_text(original, encoding="utf-8")
            with self.assertRaises(b.ProductionError):
                b.retract_entity(root, "knowledge/application/API-PAY.md", retract_authorized=False)
            self.assertEqual(entity.read_text(encoding="utf-8"), original)
            result = b.retract_entity(root, "knowledge/application/API-PAY.md", retract_authorized=True)
            updated = entity.read_text(encoding="utf-8")
            self.assertTrue(entity.is_file())
            self.assertNotEqual(updated, original)
            self.assertIn("支付", updated)
            self.assertTrue(result["retracted"])
            self.assertFalse(result["deleted"])
            self.assertFalse(result["advances_scan_baseline"])

    def test_unresolved_conflict_blocks_directed_update(self):
        with self.assertRaises(b.ProductionError):
            b.preview_entity_write(
                Path("."), "knowledge/application/API-PAY.md",
                content="x", authorized=True, conflicts_closed=False, existing=True,
                governance_pass=True)

    def test_apply_checks_references_before_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "knowledge" / "application" / "API-PAY.md"
            target.parent.mkdir(parents=True)
            content = (
                "---\nid: API-PAY\ntitle: 支付\nhierarchy: API\n"
                "perspective: application\nlayer_scope: application\n---\n"
                "# 支付\n\n[missing](NO-SUCH.md)\n"
            )
            plan = b.preview_entity_write(
                root, "knowledge/application/API-PAY.md",
                content=content, authorized=True, conflicts_closed=True, governance_pass=True,
            )
            with self.assertRaises(b.ProductionError):
                b.apply_entity_write(root, plan, approve=plan["approval"])
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
