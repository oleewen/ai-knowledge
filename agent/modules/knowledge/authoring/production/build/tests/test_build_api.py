"""Build tests: first entity, archived chapter selection, update guards, resume."""
from __future__ import annotations

import sys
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


if __name__ == "__main__":
    unittest.main()
