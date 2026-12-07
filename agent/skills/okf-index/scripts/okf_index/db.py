"""SQLite index schema and atomic build for okf-index."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from okf_index.config import IndexConfig
from okf_index.graph import GraphBuild
from okf_index.scan import Document, parse_frontmatter

SCHEMA_VERSION = 1
TRUST_FORMULA = "ai-knowledge/trust-v1"
IDENTITY_UNVERIFIED = "UNVERIFIED"

REQUIRED_TABLES = (
    "documents",
    "documents_fts",
    "entities",
    "relations",
    "federation",
    "meta",
)

_SCHEMA_SQL = """
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    layer TEXT NOT NULL,
    kind TEXT NOT NULL,
    type TEXT,
    title TEXT,
    description TEXT,
    tags_json TEXT NOT NULL,
    body TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    mtime_ns INTEGER NOT NULL,
    is_concept INTEGER NOT NULL,
    is_entity INTEGER NOT NULL
);

CREATE VIRTUAL TABLE documents_fts USING fts5(
    title, description, body,
    content='documents', content_rowid='id', tokenize='trigram'
);

CREATE TABLE entities (
    node_key TEXT PRIMARY KEY,
    id TEXT,
    full_id TEXT,
    path TEXT,
    layer TEXT,
    type TEXT,
    perspective TEXT,
    hierarchy TEXT,
    layer_scope TEXT,
    identity_status TEXT,
    timestamp TEXT
);

CREATE TABLE relations (
    source_key TEXT,
    verb TEXT,
    target_key TEXT,
    target_id TEXT,
    section TEXT,
    status TEXT,
    origin TEXT
);

CREATE TABLE federation (
    source_root TEXT,
    entry_type TEXT,
    target_layer TEXT,
    target_id TEXT,
    repository TEXT,
    path TEXT,
    "dir" TEXT,
    status TEXT
);

CREATE TABLE meta (
    schema_version INTEGER NOT NULL,
    trust_formula TEXT NOT NULL,
    built_at TEXT NOT NULL,
    source_layer TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class BuildResult:
    index_db: Path
    documents: int
    concepts: int
    entities: int
    warnings: list


def _built_at() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_db(db_path: Path) -> None:
    con = sqlite3.connect(str(db_path))
    try:
        tables = {
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            )
        }
        missing = [name for name in REQUIRED_TABLES if name not in tables]
        if missing:
            raise ValueError("索引缺少表: %s" % ", ".join(missing))
        count = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        if count == 0:
            raise ValueError("索引文档数为 0")
    finally:
        con.close()


def build_index(
    config: IndexConfig,
    documents: list[Document],
    graph: GraphBuild | None = None,
) -> BuildResult:
    """Build the derived SQLite index atomically.

    A temporary database is written under ``{DOC_DIR}/.knowledge-index/`` and
    ``os.replace``d into place only after schema and non-zero document count
    validation pass. On any failure the temporary file is removed and a
    previously built index is left untouched.

    When ``graph`` is provided, its entities, relations and federation rows
    replace the per-document entity insert. Documents are still indexed.
    """
    warnings: list = []
    concepts = 0
    entities = 0

    config.index_dir.mkdir(parents=True, exist_ok=True)
    gitignore = config.index_dir / ".gitignore"
    gitignore.write_text("*\n", encoding="utf-8")

    fd, tmp_name = tempfile.mkstemp(
        prefix=".knowledge-", suffix=".sqlite3", dir=str(config.index_dir)
    )
    os.close(fd)
    tmp_path = Path(tmp_name)

    try:
        con = sqlite3.connect(str(tmp_path))
        try:
            con.executescript(_SCHEMA_SQL)
            for doc in documents:
                meta, _body, warning = parse_frontmatter(doc.raw)
                if warning:
                    warnings.append("%s: %s" % (doc.path, warning))
                if doc.is_concept:
                    concepts += 1
                con.execute(
                    "INSERT INTO documents(path, layer, kind, type, title, description, "
                    "tags_json, body, content_hash, mtime_ns, is_concept, is_entity) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        doc.path,
                        doc.layer,
                        doc.kind,
                        doc.type,
                        doc.title,
                        doc.description,
                        json.dumps(doc.tags, ensure_ascii=False),
                        doc.body,
                        doc.content_hash,
                        doc.mtime_ns,
                        int(doc.is_concept),
                        int(doc.is_entity),
                    ),
                )
                if graph is None and doc.is_entity:
                    entities += 1
                    node_key = "%s:%s" % (doc.layer, doc.path)
                    con.execute(
                        "INSERT INTO entities(node_key, id, full_id, path, layer, type, "
                        "perspective, hierarchy, layer_scope, identity_status, timestamp) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            node_key,
                            meta.get("id"),
                            None,
                            doc.path,
                            doc.layer,
                            doc.type,
                            meta.get("perspective"),
                            meta.get("hierarchy"),
                            meta.get("layer_scope"),
                            IDENTITY_UNVERIFIED,
                            doc.timestamp,
                        ),
                    )
            if graph is not None:
                con.executemany(
                    "INSERT INTO entities(node_key, id, full_id, path, layer, type, "
                    "perspective, hierarchy, layer_scope, identity_status, timestamp) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        (
                            row.node_key,
                            row.id,
                            row.full_id,
                            row.path,
                            row.layer,
                            row.type,
                            row.perspective,
                            row.hierarchy,
                            row.layer_scope,
                            row.identity_status,
                            row.timestamp,
                        )
                        for row in graph.entities
                    ],
                )
                con.executemany(
                    "INSERT INTO relations(source_key, verb, target_key, target_id, "
                    "section, status, origin) VALUES(?,?,?,?,?,?,?)",
                    [
                        (
                            row.source_key,
                            row.verb,
                            row.target_key,
                            row.target_id,
                            row.section,
                            row.status,
                            row.origin,
                        )
                        for row in graph.relations
                    ],
                )
                con.executemany(
                    'INSERT INTO federation(source_root, entry_type, target_layer, '
                    'target_id, repository, path, "dir", status) VALUES(?,?,?,?,?,?,?,?)',
                    [
                        (
                            row.source_root,
                            row.entry_type,
                            row.target_layer,
                            row.target_id,
                            row.repository,
                            row.path,
                            row.dir,
                            row.status,
                        )
                        for row in graph.federation
                    ],
                )
                entities = len(graph.entities)
                for warning in graph.warnings:
                    if warning not in warnings:
                        warnings.append(warning)
            con.execute("INSERT INTO documents_fts(documents_fts) VALUES('rebuild')")
            con.execute(
                "INSERT INTO meta(schema_version, trust_formula, built_at, source_layer) "
                "VALUES(?,?,?,?)",
                (SCHEMA_VERSION, TRUST_FORMULA, _built_at(), config.layer),
            )
            con.commit()
        finally:
            con.close()

        _validate_db(tmp_path)
        os.replace(tmp_path, config.index_db)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return BuildResult(
        index_db=config.index_db,
        documents=len(documents),
        concepts=concepts,
        entities=entities,
        warnings=warnings,
    )
