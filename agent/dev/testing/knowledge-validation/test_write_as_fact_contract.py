"""Contract tests for write-time fact conflict gates and skill integration."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[4]
GATE = ROOT / "agent/modules/knowledge/authoring/contracts/write-as-fact.md"
SKILLS = (
    "kn-build",
    "kn-archive",
    "kn-extract",
    "kn-distill",
    "doc-revise",
)
CONFLICT_CASE_IDS = {
    "kn-build": "kn-build-trigger-001",
    "kn-archive": "kn-archive-trigger-001",
    "kn-extract": "kn-extract-trigger-001",
    "kn-distill": "kn-distill-trigger-001",
    "doc-revise": "doc-revise-trigger-001",
    "kb-upgrade": "kb-upgrade-trigger-001",
}


class WriteAsFactContractTests(unittest.TestCase):
    def test_shared_contract_defines_states_levels_and_record(self):
        self.assertTrue(GATE.is_file(), "missing shared write-as-fact contract")
        text = GATE.read_text(encoding="utf-8")
        for marker in (
            "写入即事实",
            "HARD",
            "SEMANTIC",
            "POSSIBLE",
            "UNVERIFIED",
            "facts.conflict_check",
            "PASS",
            "CONFLICT",
            "NOT_APPLICABLE",
            "update_existing",
            "limit_scope",
            "reject_candidate",
            "governance_decision",
            "source_snapshots",
            "target_snapshots",
            "write_authorization",
            "重新执行冲突扫描",
        ):
            self.assertIn(marker, text)

    def test_entity_profile_has_no_fact_status_field(self):
        template = (ROOT / "agent/modules/knowledge/instance/document/assets/entity-template.md").read_text(encoding="utf-8")
        schema = (ROOT / "agent/modules/knowledge/instance/document/assets/knowledge-schema-template.json").read_text(encoding="utf-8")
        semantics = (ROOT / "agent/modules/knowledge/instance/contracts/okf.md").read_text(encoding="utf-8")
        for text in (template, schema, semantics):
            self.assertNotIn("fact_status:", text)
        self.assertNotIn("`fact_status` 是可选实体扩展", semantics)

    def test_write_skills_reference_shared_gate(self):
        for skill in SKILLS:
            with self.subTest(skill=skill):
                gates = ROOT / f"agent/skills/{skill}/references/gates.md"
                skill_md = ROOT / f"agent/skills/{skill}/SKILL.md"
                self.assertTrue(gates.is_file() or skill_md.is_file())
                text = ""
                if gates.is_file():
                    text += gates.read_text(encoding="utf-8")
                if skill_md.is_file():
                    text += skill_md.read_text(encoding="utf-8")
                self.assertTrue(
                    "冲突" in text or "write-as-fact" in text or "停写" in text,
                    skill,
                )

    def test_write_skill_evals_cover_conflict_block_and_resolved_write(self):
        for skill, case_id in CONFLICT_CASE_IDS.items():
            with self.subTest(skill=skill):
                suite = json.loads((ROOT / f"agent/skills/{skill}/evals/evals.json").read_text(encoding="utf-8"))
                case = next((item for item in suite["evals"] if item.get("id") == case_id), None)
                self.assertIsNotNone(case, f"{skill} missing {case_id}")


if __name__ == "__main__":
    unittest.main()
