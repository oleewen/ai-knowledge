"""Archive tests: handoff before chapter, zero-write guards, settlement retry."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.production import archive as ar  # noqa: E402
from modules.knowledge.authoring.authoring import overview as ov  # noqa: E402


class ArchiveApiTests(unittest.TestCase):
    def test_structured_change_registers_handoff_before_chapter_write(self):
        events = []
        records: list[dict] = []

        def write_chapter(chapter, content):
            events.append(("write", chapter))
            return True

        result = ar.archive_chapter(
            overview_key="支付", chapter="knowledge/application/arch.md", chapter_anchor="#支付",
            content="正文", authorized=True, governance_pass=True,
            records=records, structured_change=True, entity_id="MS-PAY", fields=["maps_to"],
            old={}, target={"maps_to": "AGG-B"}, basis="overview", affected_refs=["API-refund.md"],
            write_chapter=write_chapter,
        )
        self.assertTrue(result.accepted)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["entity_id"], "MS-PAY")
        self.assertEqual(events, [("write", "knowledge/application/arch.md")])

    def test_unauthorized_or_unverified_or_stale_baseline_zero_write(self):
        called = []
        base = dict(overview_key="k", chapter="c", chapter_anchor="#a", content="t",
                    write_chapter=lambda *a: called.append(a) or True)
        for kwargs in (
            {"authorized": False, "governance_pass": True},
            {"authorized": True, "governance_pass": False},
            {"authorized": True, "governance_pass": True, "baseline_matches": False},
        ):
            with self.assertRaises(ar.ArchiveError):
                ar.archive_chapter(**{**base, **kwargs})
        self.assertEqual(called, [])

    def test_missing_build_keeps_handoff_open_and_does_not_start_build(self):
        records: list[dict] = []
        result = ar.archive_chapter(
            overview_key="支付", chapter="knowledge/application/arch.md", chapter_anchor="#支付",
            content="正文", authorized=True, governance_pass=True,
            records=records, structured_change=True, entity_id="MS-PAY", fields=["maps_to"],
            old={}, target={"maps_to": "AGG-B"}, basis="overview", affected_refs=["API-refund.md"],
            write_chapter=lambda chapter, content: True,
        )
        status = ar.handoff_status(records, build_available=False)
        self.assertTrue(result.accepted)
        self.assertTrue(status["open"])
        self.assertFalse(status["started_build"])
        self.assertEqual(status["next_action"], "handoff")

    def test_settle_requires_acceptance_and_can_retry(self):
        table = ov.OverviewTable([ov.OverviewItem("支付", "x", ("A",))])
        with self.assertRaises(ar.ArchiveError):
            ar.retry_settlement(table, ["支付"], chapter_accepted=False)
        settled = ar.retry_settlement(table, ["支付"], chapter_accepted=True)
        self.assertEqual(ov.unsettled(settled), ())


if __name__ == "__main__":
    unittest.main()
