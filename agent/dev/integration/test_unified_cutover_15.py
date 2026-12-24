"""Ticket #15: unified candidate contract / old-name boundary checks."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/"agent"
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.sdx.architecture import ArchitectureError, check_formal_delivery  # noqa: E402
from modules.sdx.shared import COVERAGE_STATES, DERIVED_VIEWS  # noqa: E402

class UnifiedCutover15Tests(unittest.TestCase):
    def test_candidate_has_one_public_contract_surface(self):
        schema=json.loads((AGENT/"modules/knowledge/ontology/model/schemas/schema.json").read_text())
        self.assertEqual(len(schema["classes"]["types"]),40)
        self.assertEqual(len(DERIVED_VIEWS),8)
        self.assertEqual(len(COVERAGE_STATES),5)
        for old in ("CAP","MDG","SLN","BL","PL"):
            self.assertNotIn(old,{x["hierarchy"] for x in schema["classes"]["types"]})
    def test_old_skill_names_are_absent_from_active_skills(self):
        for old in ("sdx-feature","sdx-function-spec","sdx-business"):
            self.assertFalse((AGENT/"skills"/old).exists(),old)
        for current in ("sdx-srs","sdx-fsd","sdx-test"):
            self.assertTrue((AGENT/"skills"/current/"SKILL.md").is_file(),current)
        stale = ("sdx-fsd-spec", "sdx-feature", "sdx-function-spec", "FEATURE 概览", "FEATURE §")
        for root in (AGENT/"modules"/"sdx", AGENT/"skills"/"sdx-srs", AGENT/"skills"/"sdx-fsd", AGENT/"skills"/"sdx-test"):
            for path in root.rglob("*"):
                if not path.is_file() or path.suffix not in (".md", ".yaml", ".json", ".py"): continue
                text = path.read_text(encoding="utf-8", errors="replace")
                for token in stale:
                    self.assertNotIn(token, text, (path, token))
    def test_formal_delivery_remains_read_only(self):
        root=AGENT/"modules/sdx/architecture/tests"
        with self.assertRaises((ArchitectureError,ValueError,OSError)):
            check_formal_delivery(root/"missing-asd.md",root/"missing-baseline.json")
