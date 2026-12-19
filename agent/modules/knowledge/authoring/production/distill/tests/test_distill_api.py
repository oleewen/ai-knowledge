"""Distill tests: layer edges, in-scope replacement, coverage gaps."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.production import distill as d  # noqa: E402


class DistillApiTests(unittest.TestCase):
    def test_layer_edges_are_explicit(self):
        d.validate_edge("system", "application")
        d.validate_edge("solution", "system")
        d.validate_edge("company", "solution")
        with self.assertRaises(d.DistillError):
            d.validate_edge("application", "system")
        with self.assertRaises(d.DistillError):
            d.validate_edge("company", "system")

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


if __name__ == "__main__":
    unittest.main()
