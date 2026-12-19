"""Revise tests: read-only discovery is not write permission; batched acceptance."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.maintenance import revise as r  # noqa: E402


class ReviseApiTests(unittest.TestCase):
    def test_discovery_is_read_only(self):
        found = r.discover_related("a\nold term\nb\n", pattern="term")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].read_only)
        self.assertEqual(found[0].reason, "backlink")

    def test_batches_reject_unauthorized_or_ungoverned(
        self,
    ):
        intent = r.ReviseIntent("fact", ("a.md",))
        batches = r.plan_batches(intent, {"a.md": {"x": "y"}, "b.md": {"x": "y"}})
        self.assertEqual([b.name for b in batches], ["main", "related"])
        with self.assertRaises(r.ReviseError):
            r.apply_batch(batches[0], authorized=False, governed=True, baseline_ok=True)
        with self.assertRaises(r.ReviseError):
            r.apply_batch(batches[0], authorized=True, governed=False, baseline_ok=True)
        with self.assertRaises(r.ReviseError):
            r.apply_batch(batches[0], authorized=True, governed=True, baseline_ok=False)
        r.apply_batch(batches[0], authorized=True, governed=True, baseline_ok=True)

    def test_open_inconsistency_blocks_overall_acceptance(self):
        intent = r.ReviseIntent("term", ("a.md",))
        batch = r.plan_batches(intent, {"a.md": {"x": "y"}})[0]
        r.apply_batch(batch, authorized=True, governed=True, baseline_ok=True)
        self.assertTrue(r.acceptance([batch]))
        self.assertFalse(r.acceptance([batch], open_inconsistencies=["a.md: unresolved link"]))

    def test_delete_requires_explicit_authorization(self):
        with self.assertRaises(r.ReviseError):
            r.delete_requires_authorization(delete_authorized=False)
        with self.assertRaises(r.ReviseError):
            r.delete_requires_authorization(delete_authorized=True, dependencies_verified=False)
        r.delete_requires_authorization(delete_authorized=True)

    def test_not_applicable_only_with_diff_proof(self):
        self.assertFalse(r.not_applicable(r.ReviseIntent("fact", ("a.md",), "diff")))
        self.assertFalse(r.not_applicable(r.ReviseIntent("typo", ("a.md",), "")))
        self.assertTrue(r.not_applicable(r.ReviseIntent("typo", ("a.md",), "--- a\n+++ b\n-x\n+y\n")))


if __name__ == "__main__":
    unittest.main()
