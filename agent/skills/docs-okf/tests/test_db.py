"""SQLite schema and atomic build tests for okf-index."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.config import IndexConfig  # noqa: E402
from okf_index.db import BuildResult, build_index  # noqa: E402
from okf_index.graph import EntityRow, FederationRow, GraphBuild, RelationRow  # noqa: E402
from okf_index.scan import Document  # noqa: E402

ENTITY_RAW = (
    "---\n"
    "type: API Endpoint\n"
    "title: 示例 API：创建\n"
    "description: 接口端点。\n"
    "tags: [application, API]\n"
    "timestamp: \"2026-06-21T08:00:00+08:00\"\n"
    "id: API-EXAMPLE\n"
    "perspective: application\n"
    "hierarchy: API\n"
    "layer_scope: application\n"
    "---\n"
    "# 示例 API：创建\n"
)

BAD_RAW = "---\ntype: application\ntags: [application\n---\nbody\n"


def _entity_doc(path: str = "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md") -> Document:
    return Document(
        path=path,
        layer="application",
        kind="entity",
        type="API Endpoint",
        title="示例 API：创建",
        description="接口端点。",
        tags=["application", "API"],
        body="# 示例 API：创建\n",
        raw=ENTITY_RAW,
        content_hash=hashlib.sha256(ENTITY_RAW.encode("utf-8")).hexdigest(),
        mtime_ns=1,
        is_concept=True,
        is_entity=True,
        timestamp="2026-06-21T08:00:00+08:00",
    )


def _doc(path: str, kind: str = "nonconcept", type_: str | None = None,
         is_concept: bool = False, is_entity: bool = False,
         raw: str | None = None, body: str | None = None) -> Document:
    raw = raw if raw is not None else "# body\n"
    body = body if body is not None else "# body\n"
    return Document(
        path=path,
        layer="application",
        kind=kind,
        type=type_,
        title=None,
        description=None,
        tags=[],
        body=body,
        raw=raw,
        content_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        mtime_ns=1,
        is_concept=is_concept,
        is_entity=is_entity,
    )


class DbBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def _config(self) -> IndexConfig:
        doc_root = self.tmp / "application"
        doc_root.mkdir(exist_ok=True)
        index_dir = doc_root / ".knowledge-index"
        return IndexConfig(
            repo=self.tmp,
            doc_root=doc_root,
            knowledge_root=doc_root,
            layer="application",
            knowledge_type="application",
            agent_tree=Path("/tmp/okf-index-unused-agents"),
            index_dir=index_dir,
            index_db=index_dir / "knowledge.sqlite3",
            config_path=self.tmp / ".docsconfig",
        )

    def _connect(self, config: IndexConfig) -> sqlite3.Connection:
        return sqlite3.connect(str(config.index_db))

    def test_schema_tables_exist(self) -> None:
        cfg = self._config()
        build_index(cfg, [_entity_doc(), _doc("README.md")])
        con = self._connect(cfg)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for name in ("documents", "documents_fts", "entities", "relations", "federation", "meta"):
                self.assertIn(name, tables)
        finally:
            con.close()

    def test_documents_columns(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        con = self._connect(cfg)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(documents)")}
            for name in ("id", "path", "layer", "kind", "type", "title", "description",
                         "tags_json", "body", "content_hash", "mtime_ns", "is_concept", "is_entity"):
                self.assertIn(name, cols)
        finally:
            con.close()

    def test_documents_fts_external_content(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        con = self._connect(cfg)
        try:
            sql = con.execute("SELECT sql FROM sqlite_master WHERE name='documents_fts'").fetchone()[0]
            self.assertIn("fts5", sql.lower())
            self.assertIn("content='documents'", sql)
            self.assertIn("content_rowid='id'", sql)
        finally:
            con.close()

    def test_entities_columns(self) -> None:
        cfg = self._config()
        build_index(cfg, [_entity_doc()])
        con = self._connect(cfg)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(entities)")}
            for name in ("node_key", "id", "full_id", "path", "layer", "type",
                         "perspective", "hierarchy", "layer_scope", "identity_status", "timestamp"):
                self.assertIn(name, cols)
        finally:
            con.close()

    def test_relations_columns(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        con = self._connect(cfg)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(relations)")}
            for name in ("source_key", "verb", "target_key", "target_id",
                         "section", "status", "origin"):
                self.assertIn(name, cols)
        finally:
            con.close()

    def test_federation_columns(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        con = self._connect(cfg)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(federation)")}
            for name in ("source_root", "entry_type", "target_layer", "target_id",
                         "repository", "path", "dir", "status"):
                self.assertIn(name, cols)
        finally:
            con.close()

    def test_meta_columns(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        con = self._connect(cfg)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(meta)")}
            for name in ("schema_version", "trust_formula", "built_at", "source_layer"):
                self.assertIn(name, cols)
        finally:
            con.close()

    def test_build_result_counts(self) -> None:
        cfg = self._config()
        docs = [_entity_doc(), _doc("README.md"), _doc("chapter.md", kind="doc-concept", type_="Architecture Chapter", is_concept=True)]
        result = build_index(cfg, docs)
        self.assertIsInstance(result, BuildResult)
        self.assertEqual(result.index_db, cfg.index_db)
        self.assertEqual(result.documents, 3)
        self.assertEqual(result.concepts, 2)
        self.assertEqual(result.entities, 1)
        self.assertEqual(result.warnings, [])

    def test_entity_row_populated(self) -> None:
        cfg = self._config()
        build_index(cfg, [_entity_doc()])
        con = self._connect(cfg)
        try:
            row = con.execute(
                "SELECT node_key, id, full_id, perspective, hierarchy, layer_scope, identity_status, timestamp FROM entities"
            ).fetchone()
            self.assertEqual(row[0], "application:knowledge/application/MS-EXAMPLE/API-EXAMPLE.md")
            self.assertEqual(row[1], "API-EXAMPLE")
            self.assertIsNone(row[2])
            self.assertEqual(row[3], "application")
            self.assertEqual(row[4], "API")
            self.assertEqual(row[5], "application")
            self.assertEqual(row[6], "UNVERIFIED")
            self.assertEqual(row[7], "2026-06-21T08:00:00+08:00")
        finally:
            con.close()

    def test_meta_populated(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        con = self._connect(cfg)
        try:
            row = con.execute(
                "SELECT schema_version, trust_formula, built_at, source_layer FROM meta"
            ).fetchone()
            self.assertEqual(row[0], 1)
            self.assertEqual(row[1], "ai-knowledge/trust-v2")
            self.assertTrue(row[2])
            self.assertEqual(row[3], "application")
        finally:
            con.close()

    def test_fts_rebuild_indexes_documents(self) -> None:
        cfg = self._config()
        build_index(cfg, [_entity_doc(), _doc("README.md")])
        con = self._connect(cfg)
        try:
            count = con.execute("SELECT COUNT(*) FROM documents_fts").fetchone()[0]
            self.assertEqual(count, 2)
        finally:
            con.close()

    def test_fts_searches_document_body(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md", body="interface content\n")])
        con = self._connect(cfg)
        try:
            rows = con.execute(
                "SELECT d.path FROM documents_fts JOIN documents d "
                "ON d.id = documents_fts.rowid WHERE documents_fts MATCH 'interface'"
            ).fetchall()
            self.assertEqual(rows, [("README.md",)])
        finally:
            con.close()

    def test_non_entities_are_not_inserted_into_entities(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md"), _doc("chapter.md", kind="doc-concept", is_concept=True)])
        con = self._connect(cfg)
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM entities").fetchone()[0], 0)
        finally:
            con.close()

    def test_invalid_yaml_warning(self) -> None:
        cfg = self._config()
        result = build_index(cfg, [_entity_doc(), _doc("bad.md", raw=BAD_RAW, body=BAD_RAW)])
        self.assertTrue(any("bad.md" in w for w in result.warnings))

    def test_gitignore_created_with_star(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        gitignore = cfg.index_dir / ".gitignore"
        self.assertTrue(gitignore.exists())
        self.assertIn("*", gitignore.read_text(encoding="utf-8"))

    def test_replace_failure_preserves_old_index_and_removes_temp(self) -> None:
        cfg = self._config()
        build_index(cfg, [_doc("README.md")])
        old_bytes = cfg.index_db.read_bytes()

        with mock.patch("okf_index.db.os.replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                build_index(cfg, [_doc("chapter.md")])

        self.assertEqual(cfg.index_db.read_bytes(), old_bytes)
        self.assertEqual(
            {path.name for path in cfg.index_dir.iterdir()},
            {"knowledge.sqlite3", ".gitignore"},
        )

    def test_existing_gitignore_is_updated_to_ignore_index(self) -> None:
        cfg = self._config()
        cfg.index_dir.mkdir()
        gitignore = cfg.index_dir / ".gitignore"
        gitignore.write_text("# stale\n", encoding="utf-8")

        build_index(cfg, [_doc("README.md")])

        self.assertEqual(gitignore.read_text(encoding="utf-8"), "*\n")

    def test_empty_documents_raises_and_no_partial_db(self) -> None:
        cfg = self._config()
        with self.assertRaises(Exception):
            build_index(cfg, [])
        self.assertFalse(cfg.index_db.exists())

    def test_atomic_failure_preserves_old_index(self) -> None:
        cfg = self._config()
        build_index(cfg, [_entity_doc(), _doc("README.md")])
        self.assertTrue(cfg.index_db.exists())
        con = self._connect(cfg)
        count_before = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        con.close()

        with self.assertRaises(Exception):
            build_index(cfg, [_entity_doc(), _entity_doc()])  # duplicate node_key

        con = self._connect(cfg)
        count_after = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        con.close()
        self.assertEqual(count_before, count_after)
        names = {p.name for p in cfg.index_dir.iterdir()}
        self.assertIn("knowledge.sqlite3", names)
        self.assertIn(".gitignore", names)
        self.assertEqual({"knowledge.sqlite3", ".gitignore"}, names)

    def test_graph_rows_replace_naive_entities(self) -> None:
        cfg = self._config()
        graph = GraphBuild(
            entities=[
                EntityRow(
                    "application:knowledge/a.md",
                    "API-EXAMPLE",
                    "APP/API-EXAMPLE",
                    "knowledge/a.md",
                    "application",
                    "API Endpoint",
                    "application",
                    "API",
                    "application",
                    "UNVERIFIED",
                    "2026-06-21T08:00:00+08:00",
                ),
                EntityRow(
                    "external:application:MS-EXAMPLE",
                    "MS-EXAMPLE",
                    None,
                    "",
                    "application",
                    "",
                    "",
                    "MS",
                    "",
                    "UNVERIFIED",
                    None,
                ),
            ],
            relations=[
                RelationRow(
                    "application:knowledge/a.md",
                    "implements_to",
                    "external:application:MS-EXAMPLE",
                    "MS-EXAMPLE",
                    "关系",
                    "UNVERIFIED",
                    "explicit",
                ),
            ],
            federation=[
                FederationRow(
                    "/tmp/src",
                    "parent",
                    "system",
                    "",
                    "https://example.test/p.git",
                    "/tmp/p",
                    "docs",
                    "UNVERIFIED",
                ),
            ],
            warnings=["graph warning"],
        )
        result = build_index(cfg, [_entity_doc(), _doc("README.md")], graph)
        self.assertEqual(result.entities, 2)
        self.assertIn("graph warning", result.warnings)
        con = self._connect(cfg)
        try:
            entities = con.execute(
                "SELECT node_key, id, full_id, timestamp FROM entities ORDER BY node_key"
            ).fetchall()
            relations = con.execute(
                "SELECT source_key, verb, target_key, target_id, section, status, origin FROM relations"
            ).fetchall()
            federation = con.execute(
                'SELECT source_root, entry_type, target_layer, target_id, repository, path, "dir", status FROM federation'
            ).fetchall()
        finally:
            con.close()
        self.assertEqual(
            entities,
            [
                ("application:knowledge/a.md", "API-EXAMPLE", "APP/API-EXAMPLE", "2026-06-21T08:00:00+08:00"),
                ("external:application:MS-EXAMPLE", "MS-EXAMPLE", None, None),
            ],
        )
        self.assertEqual(
            relations,
            [(
                "application:knowledge/a.md",
                "implements_to",
                "external:application:MS-EXAMPLE",
                "MS-EXAMPLE",
                "关系",
                "UNVERIFIED",
                "explicit",
            )],
        )
        self.assertEqual(
            federation,
            [(
                "/tmp/src",
                "parent",
                "system",
                "",
                "https://example.test/p.git",
                "/tmp/p",
                "docs",
                "UNVERIFIED",
            )],
        )
        self.assertNotIn(
            "application:knowledge/application/MS-EXAMPLE/API-EXAMPLE.md",
            [row[0] for row in entities],
        )


if __name__ == "__main__":
    unittest.main()
