"""真实交接：Archive 登记待同步，Handoff 持久化计划，Build 消费已归档章节。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
AGENT = REPO / "agent"
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))

from modules.knowledge.authoring.authoring import handoff as handoff  # noqa: E402
from modules.knowledge.authoring.production import archive as archive  # noqa: E402
from modules.knowledge.authoring.production import build as build  # noqa: E402


def _pending():
    return {
        "entity_id": "MS-PAY",
        "chapter_anchor": "knowledge/application/chapters/payment.md#支付",
        "fields": ["maps_to"],
        "old": {"maps_to": "AGG-A"},
        "target": {"maps_to": "AGG-B"},
        "basis": "source:overview/payment.md#支付",
        "chapter": "knowledge/application/chapters/payment.md",
        "entity": "knowledge/application/MS-PAY.md",
        "affected_refs": ["knowledge/application/API-refund.md"],
        "next_action": "kn-build 更新 MS-PAY 与引用",
        "acceptance": "章节、实体、引用核验通过",
    }


class HandoffChainTests(unittest.TestCase):
    def test_archive_handoff_persist_and_build_consume_same_plan(self):
        records: list[dict] = []
        written = []
        result = archive.archive_chapter(
            overview_key="支付",
            chapter="knowledge/application/chapters/payment.md",
            chapter_anchor="#支付",
            content="支付必须先授权。",
            authorized=True,
            governance_pass=True,
            records=records,
            structured_change=True,
            entity_id="MS-PAY",
            fields=["maps_to"],
            old={"maps_to": "AGG-A"},
            target={"maps_to": "AGG-B"},
            basis="overview",
            affected_refs=["knowledge/application/API-refund.md"],
            write_chapter=lambda chapter, content: written.append((chapter, content)) or True,
        )
        self.assertTrue(result.accepted)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["entity_id"], "MS-PAY")
        blockers = handoff.publish_blockers(records, scope_entities=["MS-PAY"])
        self.assertEqual(len(blockers), 1)

        plan = handoff.ChangePlan(
            origin="archive",
            action="build",
            scope=("knowledge/application/chapters/payment.md",),
            baseline=(("knowledge/application/chapters/payment.md", "abc"),),
            changes=({"entity_id": "MS-PAY", "fields": ["maps_to"]},),
            preconditions=("chapter-accepted",),
            acceptance=("entity-and-refs-verified",),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = handoff.persist_plan(Path(tmp), plan, approval="ok")
            self.assertTrue(path.is_file())
            loaded = handoff.load_plan(Path(tmp), plan.plan_id)
            self.assertEqual(loaded.plan_id, plan.plan_id)
            built = build.build_from_archived_chapter(
                "knowledge/application/chapters/payment.md",
                "#支付",
                selected=True,
            )
            self.assertEqual(built["mode"], "create")
            self.assertEqual(built["chapter"], loaded.scope[0])

        remaining = handoff.close_pending_sync(
            records,
            entity_id="MS-PAY",
            chapter_anchor=records[0]["chapter_anchor"],
            verified_fields=["maps_to"],
            verified_references=True,
        )
        self.assertEqual(remaining, [])
        self.assertEqual(written, [("knowledge/application/chapters/payment.md", "支付必须先授权。")])

    def test_unselected_chapter_cannot_start_build(self):
        with self.assertRaises(handoff.ProductionError):
            build.build_from_archived_chapter(
                "knowledge/application/chapters/payment.md",
                "#支付",
                selected=False,
            )
