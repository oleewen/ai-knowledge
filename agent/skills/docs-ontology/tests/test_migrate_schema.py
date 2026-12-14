"""1.x schema migration contracts."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ontology.migrate_schema import migrate_schema  # noqa: E402


class SchemaMigrationTests(unittest.TestCase):
    def legacy(self):
        return {
            "schema_version": "1.0.0",
            "ontology_id": "ai-knowledge/meta-ontology",
            "namespace": {"ontology": "https://ai-knowledge.local/ontology#"},
            "graphs": {
                "ontology": "urn:ai-knowledge:graph:ontology",
                "asserted": "urn:ai-knowledge:graph:asserted",
                "inferred": "urn:ai-knowledge:graph:inferred",
                "federation": "urn:ai-knowledge:graph:federation",
            },
            "classes": {"types": []},
            "properties": {
                "verbs": {"parent": {"label": "父节点", "verb": "parent"}},
                "data": {"amount": {"label": "金额"}},
            },
            "profiles": {
                "entity": {
                    "metadata_fields": {"full_id": {"type": "string"}},
                    "fields": {"relations": ["parent"]},
                }
            },
        }

    def test_migrates_legacy_groups_and_removes_aliases(self):
        migrated = migrate_schema(self.legacy())
        self.assertEqual(migrated["schema_version"], "2.0.0")
        self.assertNotIn("verbs", migrated["properties"])
        self.assertEqual(migrated["properties"]["relations"]["parent"]["verb"], "parent")
        self.assertIn("full_id", migrated["properties"]["meta"])
        self.assertNotIn("metadata_fields", migrated["profiles"]["entity"])
        self.assertEqual(migrated["profiles"]["entity"]["fields"]["meta"], ["full_id"])
        self.assertEqual(migrated["graphs"]["meta"], "urn:ai-knowledge:graph:meta")
        self.assertEqual(migrated["behaviors"], {})
        self.assertEqual(migrated["axioms"], {})

    def test_migration_is_idempotent(self):
        first = migrate_schema(self.legacy())
        second = migrate_schema(first)
        self.assertEqual(first, second)
        self.assertEqual(second, migrate_schema(copy.deepcopy(second)))


if __name__ == "__main__":
    unittest.main()
