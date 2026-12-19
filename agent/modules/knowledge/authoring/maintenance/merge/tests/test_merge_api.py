"""Merge tests: chunking, per-item resolution, unadopted content and source safe."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.maintenance import merge as m  # noqa: E402


class MergeApiTests(unittest.TestCase):
    def test_chunk_document_by_h2_h3(self):
        chunks = m.chunk_document("# Guide\n\n## A\n\nbody a\n\n### A1\n\nsub\n\n## B\n\nbody b\n")
        self.assertEqual([c.heading for c in chunks], ["A", "A1", "B"])
        self.assertEqual([c.level for c in chunks], [2, 3, 2])

    def test_unadopted_content_is_preserved_and_source_untouched(self):
        source = "## Payment\n\nNew fact.\n\n## Skipme\n\nShould not appear.\n"
        target = "# Guide\n\n## Payment\n\nOld fact.\n\n## Keep\n\nKEEP\n"
        chunks = m.chunk_document(source)
        plan = m.plan_merge(source, target, [m.Resolution(0, "adopt"), m.Resolution(1, "skip")])
        result = m.apply_merge(target, plan)
        self.assertIn("New fact.", result)
        self.assertNotIn("Should not appear.", result)
        self.assertIn("KEEP", result)
        # source stayed a plain string (no mutation)
        self.assertEqual(source, "## Payment\n\nNew fact.\n\n## Skipme\n\nShould not appear.\n")

    def test_conflict_blocks_write(self):
        source = "## Payment\n\nNew fact.\n"
        chunks = m.chunk_document(source)
        plan = m.plan_merge(source, "", [m.Resolution(0, "conflict", "conflicting definition")])
        with self.assertRaises(m.MergeError):
            m.apply_merge("", plan)
        with self.assertRaises(m.MergeError):
            m.plan_merge(source, "", [])

    def test_write_requires_authorization_and_baseline(self):
        with self.assertRaises(m.MergeError):
            m.require_write(authorized=False, baseline_ok=True)
        with self.assertRaises(m.MergeError):
            m.require_write(authorized=True, baseline_ok=False)
        m.require_write(authorized=True, baseline_ok=True)


if __name__ == "__main__":
    unittest.main()
