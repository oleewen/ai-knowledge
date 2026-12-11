"""FTS5 trigram section indexing contract tests."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.fts import (
    fts5_trigram_available,
    search_sections,
)
from ontology.source import scan_sections
from ontology.store import StrictStore


class FTSTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.doc_root = self.root / "company"
        self.knowledge_root = self.doc_root / "knowledge"
        self.knowledge_root.mkdir(parents=True)
        self.config = {
            "repo_root": self.root,
            "doc_root": self.doc_root,
            "knowledge_root": self.knowledge_root,
        }
        self.db_path = self.doc_root / ".knowledge-index" / "knowledge.sqlite3"
        self.store = StrictStore(self.db_path)
        self.store.initialize()

    def tearDown(self) -> None:
        self.store.close()
        self.temp.cleanup()

    def _write_entity(self) -> None:
        path = self.knowledge_root / "business" / "A-EXAMPLE.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            """---\nontology:\n  schema_version: 1\n  full_id: "A-EXAMPLE"\n  type: "Business Domain"\n  title: "Strict Section"\n  description: "FrontmatterTokenOnly"\n  tags: ["business", "BD"]\n  timestamp: "2026-12-10T00:00:00+08:00"\n  hierarchy: "BD"\n---\n# Strict Section\n\nStrictTermBody\n\n## Code\n\n```python\nCodeBlockToken = 1\n```\n""",
            encoding="utf-8",
        )

    def test_trigram_fts5_is_available(self) -> None:
        self.assertTrue(fts5_trigram_available(self.store.connection))
        row = self.store.connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='document_sections_fts'"
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertIn("tokenize='trigram'", row[0].lower())

    def test_section_hit_contains_path_title_lines_and_full_id(self) -> None:
        self._write_entity()
        sections = scan_sections(self.config)
        for section in sections:
            self.store.add_section(section)
        from ontology.fts import build_fts

        build_fts(self.store.connection, sections)
        hits = search_sections(self.store.connection, "StrictTermBody")
        self.assertEqual(len(hits), 1)
        hit = hits[0]
        self.assertEqual(hit["path"], "company/knowledge/business/A-EXAMPLE.md")
        self.assertEqual(hit["full_id"], "A-EXAMPLE")
        self.assertIn("Strict Section", hit["title_path"])
        self.assertLessEqual(hit["line_start"], hit["line_end"])
        self.assertIn("snippet", hit)
        self.assertIn("score", hit)

    def test_code_blocks_are_indexed_but_frontmatter_is_excluded(self) -> None:
        self._write_entity()
        sections = scan_sections(self.config)
        for section in sections:
            self.store.add_section(section)
        from ontology.fts import build_fts

        build_fts(self.store.connection, sections)
        self.assertEqual(len(search_sections(self.store.connection, "CodeBlockToken")), 1)
        self.assertEqual(search_sections(self.store.connection, "FrontmatterTokenOnly"), [])

    def test_missing_trigram_returns_not_run(self) -> None:
        from unittest import mock
        from ontology.store import StoreBuildResult, build_asserted_store

        with mock.patch("ontology.store.fts5_trigram_available", return_value=False):
            result = build_asserted_store(
                self.config,
                {},
                [],
                self.db_path,
            )
        self.assertIsInstance(result, StoreBuildResult)
        self.assertEqual(result.status.value, "NOT_RUN")


if __name__ == "__main__":
    unittest.main()
