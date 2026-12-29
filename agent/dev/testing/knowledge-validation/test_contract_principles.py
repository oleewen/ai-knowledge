"""Guard architecture/knowledge principle ownership and canonical paths."""
from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[4]
ARCHITECTURE = ROOT / "agent/modules/core/engineering/contracts/architecture.md"
ARCHITECTURE_BODY = ROOT / "agent/modules/core/engineering/contracts/architecture.md"
PRINCIPLES = ROOT / "agent/modules/knowledge/ontology/model/contracts/principles.md"
COMPANY_ARCHITECTURE = ROOT / "enterprise/architecture-principles.md"
MIGRATION_SCRIPT = ROOT / "agent/scripts/migrate_contract_docs.py"
SCAN_ROOTS = ("agent", "enterprise", "business", "system", "application")
SCAN_SUFFIXES = {".md", ".py", ".sh", ".yaml", ".yml", ".json", ".cjs"}
RETIRED_MARKERS = (
    "enterprise/architecture-principles.md",
    "id: architecture-principles",
    "migrate_contract_docs",
)


class ContractPrinciplesTests(unittest.TestCase):
    def test_canonical_files_and_retired_paths(self):
        self.assertTrue(ARCHITECTURE.is_file())
        self.assertTrue(PRINCIPLES.is_file())
        self.assertFalse(COMPANY_ARCHITECTURE.exists())
        self.assertFalse(MIGRATION_SCRIPT.exists())

    def test_architecture_owner_metadata_and_scope(self):
        text = ARCHITECTURE_BODY.read_text(encoding="utf-8")
        self.assertIn("id: architecture\n", text)
        self.assertIn('version: "2.2"\n', text)
        self.assertIn("last_reviewed: 2026-09-15\n", text)
        self.assertIn("approved_by: Architecture Board\n", text)
        self.assertIn("Architecture Board", text)
        self.assertIn("Agent 语义树", text)
        self.assertIn("MP-01", text)
        self.assertIn("MP-02", text)
        self.assertIn("AP-01", text)
        self.assertIn("AP-09", text)
        self.assertNotIn("| KP-01 |", text)

    def test_principles_keep_knowledge_scope(self):
        text = PRINCIPLES.read_text(encoding="utf-8")
        self.assertIn('version: "2.1"\n', text)
        self.assertIn("KP-01", text)
        self.assertNotIn("| MP-01 |", text)
        self.assertNotIn("| AP-01 |", text)
        self.assertIn(
            "[architecture.md](../../../../core/engineering/contracts/architecture.md)",
            text,
        )

    def test_navigation_and_known_semantic_links(self):
        company_design = (ROOT / "enterprise/DESIGN.md").read_text(encoding="utf-8")
        knowledge_readme = (ROOT / "agent/modules/knowledge/README.md").read_text(encoding="utf-8")
        simplify = (ROOT / "agent/modules/core/writing/contracts/simplify.md").read_text(encoding="utf-8")

        self.assertIn("../agent/modules/core/engineering/contracts/architecture.md", company_design)
        self.assertIn("../agent/modules/knowledge/ontology/model/contracts/principles.md", company_design)
        chapter = "| 应用 | 应用架构原则 | `architecture-principles.md` |"
        self.assertEqual(company_design.count(chapter), 1)
        self.assertTrue((ROOT / "enterprise/knowledge/application/chapters/architecture-principles.md").is_file())
        self.assertNotIn("architecture-principles.md", company_design.replace(chapter, ""))
        self.assertIn("core/engineering/contracts/architecture.md", knowledge_readme)
        self.assertIn("ontology/model/contracts/principles.md", knowledge_readme)
        self.assertIn("[doc-simplify/SKILL.md](../../../../skills/doc-simplify/SKILL.md)", simplify)
        self.assertIn("knowledge/ontology/model/contracts/principles.md", simplify)
        self.assertNotIn("enterprise/architecture-principles.md", simplify)

    def test_no_retired_path_residue_outside_this_test(self):
        self_path = Path(__file__).resolve()
        offenders = []
        for base in SCAN_ROOTS:
            for path in (ROOT / base).rglob("*"):
                if path.resolve() == self_path or not path.is_file():
                    continue
                if path.suffix not in SCAN_SUFFIXES or path.stat().st_size > 1_000_000:
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                for marker in RETIRED_MARKERS:
                    if marker in text:
                        offenders.append(f"{path.relative_to(ROOT)} :: {marker}")
        self.assertEqual([], offenders)


if __name__ == "__main__":
    unittest.main()
