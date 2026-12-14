"""Schema-term FTS stays separate from Markdown section FTS."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR), str(REPO_ROOT / "agent/scripts/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.compose import compose_schemas  # noqa: E402
from ontology.query import search  # noqa: E402
from ontology.schema import Schema, load_meta_schema, schema_source_hash  # noqa: E402
from ontology.store import build_asserted_store  # noqa: E402


def _domain_document(meta: Schema) -> dict:
    return {
        "schema_version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/fts-test",
        "namespace": "urn:ai-knowledge:domain:fts-test:",
        "extends": {
            "id": meta["ontology_id"],
            "version": meta["schema_version"],
            "sha256": schema_source_hash(meta.path),
        },
        "classes": {
            "ChargeBill": {
                "label": "收费账单",
                "hierarchy": "ENT",
                "subClassOf": f"{meta['namespace']['ontology']}ENT",
            }
        },
        "properties": {
            "meta": {},
            "data": {"charge_amount": {"label": "应收金额", "datatype": "xsd:decimal"}},
            "relations": {},
        },
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {
            "collect": {"label": "收款行为", "owner_class": "ChargeBill", "kind": "action"}
        },
        "axioms": {
            "charge-bill-disjoint-receipt": {
                "kind": "disjointWith",
                "subject": "ChargeBill",
                "object": "ChargeBill",
                "scope": "domain",
                "source": "domain-schema",
                "rule_id": "domain.disjoint",
            }
        },
        "build": {},
    }


class DomainFTSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load_meta_schema(REPO_ROOT, "agent")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.docs = self.root / "docs"
        (self.docs / "knowledge").mkdir(parents=True)
        domain_path = self.docs / "ontology" / "schema.json"
        domain_path.parent.mkdir(parents=True)
        document = _domain_document(self.meta)
        domain_path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
        self.composed = compose_schemas(self.meta, Schema(document, domain_path))
        self.db_path = self.docs / ".knowledge-index" / "fts.sqlite3"
        self.config = {
            "repo_root": self.root,
            "doc_root": self.docs,
            "knowledge_root": self.docs / "knowledge",
            "schema_path": self.meta.path,
            "db_path": self.db_path,
            "scope": "all",
            "domain_gate": True,
        }

    def tearDown(self):
        self.temp.cleanup()

    def _build(self):
        result = build_asserted_store(self.config, self.composed, (), self.db_path)
        self.assertEqual(result.status.value, "PASS", result.messages)

    def test_class_property_behavior_and_axiom_are_searchable(self):
        self._build()
        expectations = {
            "收费账单": ("class", "domain", "ChargeBill"),
            "应收金额": ("property", "domain", "charge_amount"),
            "收款行为": ("behavior", "domain", "collect"),
            "charge-bill-disjoint-receipt": ("axiom", "domain", "charge-bill-disjoint-receipt"),
        }
        for query, expected in expectations.items():
            with self.subTest(query=query):
                result = search(self.config, query, limit=10)
                self.assertEqual(result.status, "PASS")
                match = next(item for item in result.results if item.get("schema_id") == expected[2])
                self.assertEqual(match["term_kind"], expected[0])
                self.assertEqual(match["ontology_scope"], expected[1])

    def test_markdown_hit_is_marked_document(self):
        path = self.docs / "knowledge" / "ENT-TEST" / "ENT-TEST.md"
        path.parent.mkdir(parents=True)
        metadata = {
            "ontology": {
                "schema_version": 1,
                "full_id": "ENT-TEST",
                "type": "Entity",
                "title": "收费账单说明",
                "description": "markdownneedle",
                "tags": ["data", "ENT"],
                "timestamp": "2026-12-10T00:00:00+08:00",
                "hierarchy": "ENT",
            }
        }
        path.write_text(
            "---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False)
            + "---\n\n# 收费账单说明\n\nmarkdownneedle\n",
            encoding="utf-8",
        )
        self._build()
        result = search(self.config, "markdownneedle", limit=10)
        self.assertTrue(result.results)
        self.assertEqual(result.results[0]["term_kind"], "document")

    def test_schema_json_never_enters_document_sections(self):
        self._build()
        connection = sqlite3.connect(self.db_path)
        try:
            count = connection.execute("SELECT COUNT(*) FROM document_sections").fetchone()[0]
            schema_count = connection.execute(
                "SELECT COUNT(*) FROM document_sections WHERE path LIKE '%/ontology/schema.json'"
            ).fetchone()[0]
            term_count = connection.execute("SELECT COUNT(*) FROM schema_terms").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(schema_count, 0)
        self.assertGreater(term_count, 0)
        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
