"""Storage package standalone tests: SQLite backend, FTS, build, atomic replace."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
_AGENT = _HERE.parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.ontology.storage import build as storage_build  # noqa: E402
from modules.knowledge.ontology.storage import fts  # noqa: E402
from modules.knowledge.ontology.storage import reader  # noqa: E402
from modules.knowledge.ontology.storage.sqlite_store import StrictStore  # noqa: E402
from modules.knowledge.ontology.model.terms import GraphIRI, Quad, Source, Term, TermKind  # noqa: E402


class StorageApiTests(unittest.TestCase):
    def test_store_reader_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "k.sqlite3"
            store = StrictStore(path)
            store.initialize()
            src = Source("s", "a.md", "A", 1, 1, "f" * 64, "b" * 64, "c" * 64)
            store.add_source(src)
            quad = Quad(GraphIRI.ASSERTED, Term(TermKind.IRI, "urn:a"), Term(TermKind.IRI, "urn:p"),
                        Term(TermKind.LITERAL, "v"), (src,), origin="asserted")
            store.add_quad(quad)
            store.close()
            conn = reader.open_readonly(path)
            try:
                self.assertIn("urn:a", [r["value"] for r in conn.execute("SELECT value FROM terms")])
                self.assertTrue(reader.entity_section_exists(conn, "missing") is False)
            finally:
                conn.close()

    def test_build_atomic_failure_keeps_old_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "enterprise"
            (doc / "knowledge").mkdir(parents=True)
            (doc / "knowledge" / "a.md").write_text("# A\n\nbody\n", encoding="utf-8")
            config = {"repo_root": root, "doc_root": doc, "knowledge_root": doc / "knowledge"}
            db = doc / ".knowledge-index" / "knowledge.sqlite3"
            result = storage_build.build_asserted_store(config, {"version": "2.0.0"}, [], db)
            self.assertEqual(result.status.value, "PASS")
            before = db.read_bytes()
            from unittest import mock
            with mock.patch.object(storage_build, "build_fts", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    storage_build.build_asserted_store(config, {"version": "2.0.0"}, [], db)
            self.assertEqual(db.read_bytes(), before)

    def test_fts_trigram_probe(self):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        try:
            self.assertTrue(fts.fts5_trigram_available(conn))
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
