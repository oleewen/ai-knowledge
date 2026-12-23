"""Distill tests: layer edges, in-scope replacement, coverage gaps."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.production import distill as d  # noqa: E402


class DistillApiTests(unittest.TestCase):
    def test_layer_edges_are_explicit(self):
        d.validate_edge("system", "application")
        d.validate_edge("business", "system")
        d.validate_edge("enterprise", "business")
        with self.assertRaises(d.DistillError):
            d.validate_edge("application", "system")
        with self.assertRaises(d.DistillError):
            d.validate_edge("enterprise", "system")

    def test_full_comparison_only_replaces_attributed_scope(self):
        cands = [
            d.DistillCandidate("k1", "x", "application", owner="app-a"),
            d.DistillCandidate("k2", "y", "application", owner="other"),
        ]
        existing = {"k2": d.DistillCandidate("k2", "old", "application")}
        plan = d.compare("system", "application", cands, existing, scope={"app-a"})
        self.assertEqual(plan.replace_keys, ("k1",))
        self.assertIn("k2", plan.preserved_keys)
        self.assertTrue(plan.writable)

    def test_unreadable_scope_reports_gap_and_blocks(self):
        plan = d.compare("system", "application", [], {}, scope={"app-a"}, readable=False)
        self.assertTrue(any("不可读" in gap for gap in plan.gaps))
        self.assertFalse(plan.writable)

    def test_attribution_scope_excludes_consumption_registrations(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "docs"
            doc.mkdir()
            (doc / "knowledge-links.yaml").write_text(
                "links:\n"
                "  - type: child\n"
                '    repository: "https://example.invalid/app.git"\n'
                '    path: "app"\n'
                '    dir: "docs"\n'
                '    name: "app-a"\n'
                '    label: "app-a"\n'
                "  - type: dependency\n"
                '    repository: "https://example.invalid/other.git"\n'
                '    path: "other"\n'
                '    dir: "docs"\n'
                '    name: "other"\n'
                '    label: "other"\n'
                "    target_layer: system\n"
                '    entity_ids: ["SYS-X"]\n',
                encoding="utf-8",
            )
            scope = d.attribution_scope(doc)
            self.assertIn("app-a", scope["owners"])
            self.assertNotIn("other", scope["owners"])
            self.assertTrue(scope["readable"])


if __name__ == "__main__":
    unittest.main()
