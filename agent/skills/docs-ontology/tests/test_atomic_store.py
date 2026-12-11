"""Atomic database replacement contract tests."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.source import scan_sections
from ontology.store import build_asserted_store


class AtomicStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.doc_root = self.root / "company"
        (self.doc_root / "knowledge").mkdir(parents=True)
        (self.doc_root / "knowledge" / "a.md").write_text("# A\n\nbody\n", encoding="utf-8")
        self.config = {
            "repo_root": self.root,
            "doc_root": self.doc_root,
            "knowledge_root": self.doc_root / "knowledge",
        }
        self.db_path = self.doc_root / ".knowledge-index" / "knowledge.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_failed_build_preserves_previous_database(self) -> None:
        build_asserted_store(self.config, {}, [], self.db_path)
        before = self.db_path.read_bytes()

        with mock.patch("ontology.store.build_fts", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                build_asserted_store(self.config, {}, [], self.db_path)

        self.assertEqual(self.db_path.read_bytes(), before)
        self.assertEqual(
            list(self.db_path.parent.glob(".knowledge.sqlite3.tmp-*")),
            [],
        )

    def test_post_replace_directory_fsync_failure_restores_previous_database(self) -> None:
        build_asserted_store(self.config, {}, [], self.db_path)
        before = self.db_path.read_bytes()
        (self.doc_root / "knowledge" / "a.md").write_text("# A\n\nnew body\n", encoding="utf-8")

        with mock.patch(
            "ontology.atomic._fsync_directory",
            side_effect=[OSError("directory fsync failed"), None],
        ):
            with self.assertRaises(OSError):
                build_asserted_store(self.config, {}, [], self.db_path)

        self.assertEqual(self.db_path.read_bytes(), before)
        self.assertEqual(list(self.db_path.parent.glob(".knowledge.sqlite3.tmp-*")), [])
        self.assertEqual(list(self.db_path.parent.glob(".knowledge.sqlite3.old-*")), [])


if __name__ == "__main__":
    unittest.main()
