"""增量任务 1：章节先归档、实体后构建、待同步字段与发布阻断。"""
from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PRODUCTION = ROOT / "agent/modules/knowledge/authoring/src/production.py"
ARCHIVE = ROOT / "agent/skills/kn-archive/references/workflow.md"
GATES = ROOT / "agent/skills/kn-archive/references/gates.md"
BUILD = ROOT / "agent/skills/kn-build/references/workflow.md"
PUBLISH = ROOT / "agent/skills/kb-publish/references/gates.md"
CONTRACT = ROOT / "agent/modules/knowledge/authoring/contracts/production-lifecycle.md"


def _load():
    if not PRODUCTION.is_file():
        raise AssertionError(f"缺少生产链路模块: {PRODUCTION}")
    spec = importlib.util.spec_from_file_location("task1_production", PRODUCTION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pending(**overrides):
    record = {
        "entity_id": "MS-PAY",
        "chapter_anchor": "knowledge/application/architecture.md#支付",
        "fields": ["maps_to"],
        "old": {"maps_to": "AGG-A"},
        "target": {"maps_to": "AGG-B"},
        "basis": "source:overview/payment.md#支付",
        "chapter": "knowledge/application/architecture.md",
        "entity": "knowledge/application/MS-PAY.md",
        "affected_refs": ["knowledge/application/API-refund.md"],
        "next_action": "kn-build 更新 MS-PAY 与引用",
        "acceptance": "章节、实体、引用核验通过",
    }
    record.update(overrides)
    return record


class Task1AuthoringTests(unittest.TestCase):
    def test_shared_contract_defines_order_pending_and_publish_gate(self):
        text = CONTRACT.read_text(encoding="utf-8")
        for marker in (
            "overview → 已归档 chapters → 实体",
            "待同步", "阻断", "章节验收", "build 失败",
            "明确撤回", "删除", "受影响引用",
        ):
            self.assertIn(marker, text)

    def test_archive_requires_entity_handoff_before_chapter(self):
        contract = CONTRACT.read_text(encoding="utf-8")
        for marker in ("实体新增或结构化事实变化", "登记", "章节", "overview", "build 失败", "明确撤回"):
            self.assertIn(marker, contract)
        self.assertTrue(ARCHIVE.is_file())
        self.assertTrue(GATES.is_file())
        self.assertIn("章节", ARCHIVE.read_text(encoding="utf-8"))

    def test_build_can_start_from_selected_archived_chapter_and_preserve_failures(self):
        contract = CONTRACT.read_text(encoding="utf-8")
        for marker in ("用户明确选择", "已归档章节", "新实体", "章节省略", "删除"):
            self.assertIn(marker, contract)
        self.assertTrue(BUILD.is_file())
        self.assertIn("preview", BUILD.read_text(encoding="utf-8"))

    def test_pending_record_is_idempotent_and_reads_latest_without_blocking_downstream_read(self):
        mod = _load()
        records = []
        mod.register_pending_sync(records, _pending())
        mod.register_pending_sync(records, _pending())
        self.assertEqual(len(records), 1)
        self.assertEqual(mod.pending_fields_for_entity(records, "MS-PAY"), ["maps_to"])
        self.assertEqual(mod.pending_fields_for_entity(records, "API-pay"), [])

    def test_publish_blockers_preserve_scope_and_clear_only_after_entity_and_refs(self):
        mod = _load()
        records = [mod.register_pending_sync([], _pending())]
        blockers = mod.publish_blockers(records, scope_entities=["MS-PAY"])
        self.assertEqual(blockers[0]["fields"], ["maps_to"])
        self.assertEqual(mod.publish_blockers(records, scope_entities=["MS-OTHER"]), [])
        still = mod.close_pending_sync(
            records, entity_id="MS-PAY", chapter_anchor="knowledge/application/architecture.md#支付",
            verified_fields=["maps_to"], verified_references=False,
        )
        self.assertEqual(len(still), 1)
        closed = mod.close_pending_sync(
            still, entity_id="MS-PAY", chapter_anchor="knowledge/application/architecture.md#支付",
            verified_fields=["maps_to"], verified_references=True,
        )
        self.assertEqual(closed, [])

    def test_publish_gate_references_pending_fields(self):
        contract = CONTRACT.read_text(encoding="utf-8")
        self.assertIn("待同步", contract)
        self.assertIn("阻断", contract)
        self.assertIn("发布", contract)
        self.assertTrue(PUBLISH.is_file())
        self.assertIn("发布", PUBLISH.read_text(encoding="utf-8") + (ROOT / "agent/skills/kb-publish/SKILL.md").read_text(encoding="utf-8"))

    def test_build_accepts_first_entity_and_rejects_unresolved_update_or_unselected_chapter(self):
        mod = _load()
        plan = mod.build_from_archived_chapter(
            "system/knowledge/business/chapters/overview.md", "#业务",
            selected=True,
        )
        self.assertEqual(plan["mode"], "create")
        with self.assertRaises(mod.ProductionError):
            mod.build_from_archived_chapter("system/knowledge/overview/a.md", "#业务", selected=True)
        with self.assertRaises(mod.ProductionError):
            mod.build_from_archived_chapter(
                "system/knowledge/business/chapters/overview.md", "#业务",
                existing_entity="APP-1", selected=True, conflicts_closed=False, authorized=True,
            )
        with self.assertRaises(mod.ProductionError):
            mod.build_from_archived_chapter(
                "system/knowledge/business/chapters/overview.md", "#业务",
                existing_entity="APP-1", selected=True, conflicts_closed=True, authorized=False,
            )

    def test_publish_validation_blocks_when_pending_and_clears_after_close(self):
        mod = _load()
        records = [mod.register_pending_sync([], _pending())]
        with self.assertRaises(mod.ProductionError) as caught:
            mod.validate_publication(records, entity_scope=["MS-PAY"])
        self.assertIn("待同步", str(caught.exception))
        mod.validate_publication(records, entity_scope=["API-OTHER"])
        closed = mod.close_pending_sync(
            records, entity_id="MS-PAY", chapter_anchor="knowledge/application/architecture.md#支付",
            verified_fields=["maps_to"], verified_references=True,
        )
        mod.validate_publication(closed, entity_scope=["MS-PAY"])


if __name__ == "__main__":
    unittest.main()
