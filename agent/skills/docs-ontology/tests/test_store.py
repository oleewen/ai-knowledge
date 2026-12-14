"""Strict term/quad SQLite store contract tests."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.model import GraphIRI, Quad, Source, Term, TermKind, unique_sources
from ontology.source import scan_sections
from ontology.store import StrictStore, build_asserted_store
from ontology.schema import build_id as schema_build_id


def source(source_id: str, path: str = "knowledge/a.md") -> Source:
    return Source(
        source_id=source_id,
        path=path,
        title_path="A",
        line_start=1,
        line_end=1,
        file_hash="f" * 64,
        line_hash="b" * 64,
        source_hash="c" * 64,
        full_id="A-1",
    )


class StrictStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "knowledge.sqlite3"
        self.store = StrictStore(self.db_path)
        self.store.initialize()

    def tearDown(self) -> None:
        self.store.close()
        self.temp.cleanup()

    def test_required_tables_and_indexes(self) -> None:
        tables = {
            row[0]
            for row in self.store.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        self.assertTrue(
            {
                "terms",
                "quads",
                "graphs",
                "sources",
                "builds",
                "document_sections",
                "document_sections_fts",
                "meta",
                "quad_sources",
                "inference_rules",
                "inference_premises",
            }.issubset(tables)
        )

        indexes = {
            row[0]: row[1]
            for row in self.store.connection.execute(
                "SELECT name, tbl_name FROM sqlite_master WHERE type='index'"
            )
        }
        expected = {
            "idx_quads_spog": "quads",
            "idx_quads_posg": "quads",
            "idx_quads_gspo": "quads",
            "idx_quads_source_id": "quads",
            "idx_quads_graph_id": "quads",
        }
        for name, table in expected.items():
            self.assertEqual(indexes.get(name), table)

        indexed_columns = {
            name: [
                row[2]
                for row in self.store.connection.execute("PRAGMA index_info(%s)" % name)
            ]
            for name in expected
        }
        self.assertEqual(indexed_columns["idx_quads_spog"], ["subject_id", "predicate_id", "object_id", "graph_id"])
        self.assertEqual(indexed_columns["idx_quads_posg"], ["predicate_id", "object_id", "subject_id", "graph_id"])
        self.assertEqual(indexed_columns["idx_quads_gspo"], ["graph_id", "subject_id", "predicate_id", "object_id"])
        self.assertEqual(indexed_columns["idx_quads_source_id"], ["source_id"])
        self.assertEqual(indexed_columns["idx_quads_graph_id"], ["graph_id"])

    def test_term_kind_constraints(self) -> None:
        term = Term(TermKind.IRI, "https://example.test/A")
        self.assertEqual(self.store.add_term(term), self.store.add_term(term))

        with self.assertRaises(ValueError):
            Term("predicate", "https://example.test/invalid")

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.connection.execute(
                "INSERT INTO terms(kind, value, datatype, language) VALUES(?,?,?,?)",
                ("invalid", "x", "", ""),
            )

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.connection.execute(
                "INSERT INTO terms(kind, value, datatype, language) VALUES(?,?,?,?)",
                ("iri", "https://example.test/dangling", "xsd:string", ""),
            )

    def test_quad_graph_and_source_join(self) -> None:
        first = source("src-a")
        second = source("src-b", "knowledge/b.md")
        self.store.add_source(first)
        self.store.add_source(second)

        quad = Quad(
            graph=GraphIRI.ASSERTED,
            subject=Term(TermKind.IRI, "https://example.test/A"),
            predicate=Term(TermKind.IRI, "https://example.test/type"),
            object=Term(TermKind.IRI, "https://example.test/B"),
            sources=(second, first),
        )
        quad_id = self.store.add_quad(quad)
        self.assertEqual(
            self.store.add_quad(
                Quad(
                    graph=GraphIRI.ASSERTED,
                    subject=quad.subject,
                    predicate=quad.predicate,
                    object=quad.object,
                    sources=(first,),
                )
            ),
            quad_id,
        )

        row = self.store.connection.execute(
            "SELECT q.source_id, g.iri FROM quads q JOIN graphs g ON g.id=q.graph_id WHERE q.id=?",
            (quad_id,),
        ).fetchone()
        self.assertEqual(row, ("src-a", GraphIRI.ASSERTED.value))
        joined = self.store.connection.execute(
            "SELECT source_id FROM quad_sources WHERE quad_id=? ORDER BY source_id",
            (quad_id,),
        ).fetchall()
        self.assertEqual(joined, [("src-a",), ("src-b",)])

    def test_graph_names_are_exact(self) -> None:
        expected = {
            "meta": "urn:ai-knowledge:graph:meta",
            "domain": "urn:ai-knowledge:graph:domain",
            "asserted": "urn:ai-knowledge:graph:asserted",
            "inferred": "urn:ai-knowledge:graph:inferred",
            "federation": "urn:ai-knowledge:graph:federation",
        }
        self.assertEqual(
            {name: GraphIRI[name.upper()].value for name in expected},
            expected,
        )
        rows = dict(
            self.store.connection.execute("SELECT name, iri FROM graphs").fetchall()
        )
        self.assertEqual(rows, expected)

    def test_inference_provenance_tables_carry_build_origin_and_target(self) -> None:
        rule_columns = {
            row[1] for row in self.store.connection.execute("PRAGMA table_info(inference_rules)")
        }
        premise_columns = {
            row[1] for row in self.store.connection.execute("PRAGMA table_info(inference_premises)")
        }
        self.assertTrue({"rule_id", "build_id", "inferred_quad_id", "origin"}.issubset(rule_columns))
        self.assertTrue({"rule_id", "premise_quad_id", "ordinal"}.issubset(premise_columns))

    def test_quad_and_unique_sources_reject_conflicting_source_ids(self) -> None:
        first = source("src-conflict", "knowledge/a.md")
        second = source("src-conflict", "knowledge/b.md")

        with self.assertRaises(ValueError):
            Quad(
                graph=GraphIRI.ASSERTED,
                subject=Term(TermKind.IRI, "https://example.test/A"),
                predicate=Term(TermKind.IRI, "https://example.test/type"),
                object=Term(TermKind.IRI, "https://example.test/B"),
                sources=(first, second),
            )
        with self.assertRaises(ValueError):
            unique_sources((first, second))

    def test_build_rejects_conflicting_source_ids(self) -> None:
        root = Path(self.temp.name) / "conflict-build"
        config = {
            "repo_root": root,
            "doc_root": root / "company",
            "knowledge_root": root / "company" / "knowledge",
        }
        config["knowledge_root"].mkdir(parents=True)
        first = source("src-conflict", "company/knowledge/a.md")
        second = source("src-conflict", "company/knowledge/b.md")

        with self.assertRaises(ValueError):
            build_asserted_store(
                config,
                {"schema_version": "1.0.0"},
                (first, second),
                config["doc_root"] / ".knowledge-index" / "knowledge.sqlite3",
            )

    def test_duplicate_quads_report_actual_persisted_count(self) -> None:
        root = Path(self.temp.name) / "duplicate-build"
        config = {
            "repo_root": root,
            "doc_root": root / "company",
            "knowledge_root": root / "company" / "knowledge",
        }
        config["knowledge_root"].mkdir(parents=True)
        (config["knowledge_root"] / "a.md").write_text("# A\n\nbody\n", encoding="utf-8")
        section = scan_sections(config)[0]
        quad = Quad(
            graph=GraphIRI.ASSERTED,
            subject=Term(TermKind.IRI, "https://example.test/A"),
            predicate=Term(TermKind.IRI, "https://example.test/type"),
            object=Term(TermKind.IRI, "https://example.test/B"),
            sources=(section.as_source(),),
        )
        db_path = config["doc_root"] / ".knowledge-index" / "knowledge.sqlite3"

        result = build_asserted_store(
            config,
            {"schema_version": "1.0.0"},
            (quad, quad),
            db_path,
        )

        self.assertEqual(result.quad_count, 1)
        connection = sqlite3.connect(str(db_path))
        try:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM quads").fetchone()[0], 1)
        finally:
            connection.close()

    def test_build_persists_exact_schema_and_source_hashes(self) -> None:
        root = Path(self.temp.name) / "hash-build"
        config = {
            "repo_root": root,
            "doc_root": root / "company",
            "knowledge_root": root / "company" / "knowledge",
        }
        config["knowledge_root"].mkdir(parents=True)
        (config["knowledge_root"] / "a.md").write_text("# A\n\nbody\n", encoding="utf-8")
        db_path = config["doc_root"] / ".knowledge-index" / "knowledge.sqlite3"
        expected_schema_hash = "1165016720040bba94987116a5ec80bbdf53c71ce9d121cdfe0ade307ad23fe5"
        expected_source_hash = "fa768c2e55a84ac55f066cc715708df2471119d2172e7daf0ddff68c4369376a"

        build_asserted_store(config, {"schema_version": "1.0.0"}, (), db_path)

        connection = sqlite3.connect(str(db_path))
        try:
            build = connection.execute(
                "SELECT schema_hash, source_hash FROM builds ORDER BY completed_at"
            ).fetchone()
            meta = dict(connection.execute("SELECT key, value FROM meta").fetchall())
        finally:
            connection.close()
        self.assertEqual(build, (expected_schema_hash, expected_source_hash))
        self.assertEqual(meta["schema_hash"], expected_schema_hash)
        self.assertEqual(meta["source_hash"], expected_source_hash)

    def test_build_id_uses_schema_policy(self) -> None:
        root = Path(self.temp.name) / "policy-build"
        config = {
            "repo_root": root,
            "doc_root": root / "company",
            "knowledge_root": root / "company" / "knowledge",
        }
        config["knowledge_root"].mkdir(parents=True)
        (config["knowledge_root"] / "a.md").write_text("# A\n\nbody\n", encoding="utf-8")
        schema = json.loads((REPO_ROOT / "agent/ontology/schema.json").read_text(encoding="utf-8"))
        schema["build"]["build_id"].update({
            "algorithm": "sha1",
            "digest_length": 12,
            "prefix": "policy-",
        })
        result = build_asserted_store(
            config,
            schema,
            (),
            config["doc_root"] / ".knowledge-index" / "knowledge.sqlite3",
        )
        self.assertEqual(result.status.value, "PASS")
        self.assertEqual(result.build_id, schema_build_id(schema, result.source_hash))
        self.assertTrue(result.build_id.startswith("policy-"))
        self.assertFalse(result.build_id.startswith("build-"))



if __name__ == "__main__":
    unittest.main()
