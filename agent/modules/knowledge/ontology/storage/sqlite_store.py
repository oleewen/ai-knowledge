"""SQLite storage schema and writer for model terms, sources and quads."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from modules.knowledge.ontology.model.terms import GRAPH_ROWS, QUAD_INDEXES, GraphIRI, Quad, Section, Source, Term

from .fts import FTSUnavailable


_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS graphs(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK(name IN ('meta','domain','asserted','inferred','federation','ontology')),
    iri TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS terms(
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('iri','literal','blank')),
    value TEXT NOT NULL,
    datatype TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    UNIQUE(kind, value, datatype, language),
    CHECK(kind='literal' OR (datatype='' AND language='')),
    CHECK(language='' OR datatype='')
);

CREATE TABLE IF NOT EXISTS sources(
    source_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    title_path TEXT NOT NULL,
    line_start INTEGER NOT NULL CHECK(line_start >= 1),
    line_end INTEGER NOT NULL CHECK(line_end >= line_start),
    file_hash TEXT NOT NULL,
    line_hash TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    entity_id TEXT,
    UNIQUE(path, line_start, line_end, line_hash)
);

CREATE TABLE IF NOT EXISTS quads(
    id INTEGER PRIMARY KEY,
    graph_id INTEGER NOT NULL REFERENCES graphs(id),
    subject_id INTEGER NOT NULL REFERENCES terms(id),
    predicate_id INTEGER NOT NULL REFERENCES terms(id),
    object_id INTEGER NOT NULL REFERENCES terms(id),
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    origin TEXT NOT NULL CHECK(origin IN ('asserted','inferred','federation')),
    UNIQUE(graph_id, subject_id, predicate_id, object_id, origin)
);

CREATE TABLE IF NOT EXISTS quad_sources(
    quad_id INTEGER NOT NULL REFERENCES quads(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    PRIMARY KEY(quad_id, source_id)
);

CREATE TABLE IF NOT EXISTS builds(
    build_id TEXT PRIMARY KEY,
    schema_hash TEXT NOT NULL,
    generator_version TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_sections(
    id INTEGER PRIMARY KEY,
    source_id TEXT NOT NULL UNIQUE REFERENCES sources(source_id),
    path TEXT NOT NULL,
    title_path TEXT NOT NULL,
    line_start INTEGER NOT NULL,
    line_end INTEGER NOT NULL,
    body TEXT NOT NULL,
    entity_id TEXT,
    file_hash TEXT NOT NULL,
    line_hash TEXT NOT NULL,
    source_hash TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS document_sections_fts USING fts5(
    path,
    title_path,
    entity_id,
    body,
    content='document_sections',
    content_rowid='id',
    tokenize='trigram'
);

CREATE TABLE IF NOT EXISTS schema_terms(
    id INTEGER PRIMARY KEY,
    term_kind TEXT NOT NULL CHECK(term_kind IN ('class','property','behavior','axiom')),
    schema_id TEXT NOT NULL,
    term_id TEXT NOT NULL,
    label TEXT NOT NULL,
    ontology_scope TEXT NOT NULL CHECK(ontology_scope IN ('meta','domain')),
    UNIQUE(ontology_scope, term_kind, schema_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS schema_terms_fts USING fts5(
    schema_id,
    label,
    content='schema_terms',
    content_rowid='id',
    tokenize='trigram'
);

CREATE TABLE IF NOT EXISTS inference_rules(
    rule_id TEXT NOT NULL,
    build_id TEXT NOT NULL,
    inferred_quad_id INTEGER NOT NULL UNIQUE REFERENCES quads(id),
    origin TEXT NOT NULL DEFAULT 'inferred' CHECK(origin='inferred'),
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY(rule_id, inferred_quad_id)
);

CREATE TABLE IF NOT EXISTS inference_premises(
    rule_id TEXT NOT NULL,
    inferred_quad_id INTEGER NOT NULL,
    premise_quad_id INTEGER NOT NULL REFERENCES quads(id),
    ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
    PRIMARY KEY(rule_id, inferred_quad_id, premise_quad_id),
    FOREIGN KEY(rule_id, inferred_quad_id) REFERENCES inference_rules(rule_id, inferred_quad_id)
);

CREATE TABLE IF NOT EXISTS meta(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_quads_spog ON quads(subject_id, predicate_id, object_id, graph_id);
CREATE INDEX IF NOT EXISTS idx_quads_posg ON quads(predicate_id, object_id, subject_id, graph_id);
CREATE INDEX IF NOT EXISTS idx_quads_gspo ON quads(graph_id, subject_id, predicate_id, object_id);
CREATE INDEX IF NOT EXISTS idx_quads_source_id ON quads(source_id);
CREATE INDEX IF NOT EXISTS idx_quads_graph_id ON quads(graph_id);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class StrictStore:
    """Connection wrapper enforcing strict term and quad constraints."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(self.path))
        self._connection.execute("PRAGMA foreign_keys = ON")

    @property
    def connection(self) -> sqlite3.Connection:
        return self._connection

    def initialize(self) -> None:
        try:
            self._connection.executescript(_SCHEMA_SQL)
            with self._connection:
                self._connection.executemany(
                    "INSERT OR IGNORE INTO graphs(name, iri) VALUES(?, ?)",
                    GRAPH_ROWS,
                )
        except sqlite3.Error as exc:
            if "trigram" in str(exc).lower() or "fts5" in str(exc).lower():
                raise FTSUnavailable(str(exc)) from exc
            raise

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "StrictStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def add_source(self, source: Source) -> Source:
        existing = self._connection.execute(
            "SELECT source_id, path, title_path, line_start, line_end, file_hash, line_hash, source_hash, entity_id "
            "FROM sources WHERE source_id=?",
            (source.source_id,),
        ).fetchone()
        if existing:
            expected = (
                source.source_id,
                source.path,
                source.title_path,
                source.line_start,
                source.line_end,
                source.file_hash,
                source.line_hash,
                source.source_hash,
                source.id,
            )
            if tuple(existing) != expected:
                raise ValueError(f"source_id 冲突: {source.source_id}")
            return source
        with self._connection:
            self._connection.execute(
                "INSERT INTO sources(source_id, path, title_path, line_start, line_end, file_hash, line_hash, source_hash, entity_id) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    source.source_id,
                    source.path,
                    source.title_path,
                    source.line_start,
                    source.line_end,
                    source.file_hash,
                    source.line_hash,
                    source.source_hash,
                    source.id,
                ),
            )
        return source

    def add_section(self, section: Section) -> int:
        self.add_source(section.as_source())
        with self._connection:
            self._connection.execute(
                "INSERT INTO document_sections(source_id, path, title_path, line_start, line_end, body, entity_id, file_hash, line_hash, source_hash) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET body=excluded.body",
                (
                    section.source_id,
                    section.path,
                    section.title_path,
                    section.line_start,
                    section.line_end,
                    section.body,
                    section.id,
                    section.file_hash,
                    section.line_hash,
                    section.source_hash,
                ),
            )
        return int(
            self._connection.execute(
                "SELECT id FROM document_sections WHERE source_id=?",
                (section.source_id,),
            ).fetchone()[0]
        )

    def add_term(self, term: Term) -> int:
        datatype = term.datatype or ""
        language = term.language or ""
        with self._connection:
            self._connection.execute(
                "INSERT INTO terms(kind, value, datatype, language) VALUES(?,?,?,?) "
                "ON CONFLICT(kind, value, datatype, language) DO NOTHING",
                (term.kind.value, term.value, datatype, language),
            )
        row = self._connection.execute(
            "SELECT id FROM terms WHERE kind=? AND value=? AND datatype=? AND language=?",
            (term.kind.value, term.value, datatype, language),
        ).fetchone()
        if row is None:
            raise RuntimeError("term insert did not produce a row")
        return int(row[0])

    def _graph_id(self, graph: GraphIRI) -> int:
        row = self._connection.execute("SELECT id FROM graphs WHERE iri=?", (graph.value,)).fetchone()
        if row is None:
            raise ValueError(f"未登记 graph IRI: {graph.value}")
        return int(row[0])

    def add_quad(self, quad: Quad) -> int:
        for source in quad.sources:
            self.add_source(source)
        subject_id = self.add_term(quad.subject)
        predicate_id = self.add_term(quad.predicate)
        object_id = self.add_term(quad.object)
        graph_id = self._graph_id(quad.graph)
        primary_source = quad.primary_source.source_id
        with self._connection:
            self._connection.execute(
                "INSERT INTO quads(graph_id, subject_id, predicate_id, object_id, source_id, origin) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(graph_id, subject_id, predicate_id, object_id, origin) DO NOTHING",
                (graph_id, subject_id, predicate_id, object_id, primary_source, quad.origin),
            )
            row = self._connection.execute(
                "SELECT id, source_id FROM quads WHERE graph_id=? AND subject_id=? AND predicate_id=? AND object_id=? AND origin=?",
                (graph_id, subject_id, predicate_id, object_id, quad.origin),
            ).fetchone()
            if row is None:
                raise RuntimeError("quad insert did not produce a row")
            quad_id = int(row[0])
            if primary_source < row[1]:
                self._connection.execute("UPDATE quads SET source_id=? WHERE id=?", (primary_source, quad_id))
            self._connection.executemany(
                "INSERT OR IGNORE INTO quad_sources(quad_id, source_id) VALUES(?,?)",
                ((quad_id, source.source_id) for source in quad.sources),
            )
        return quad_id

    def add_inference_record(
        self,
        *,
        rule_id: str,
        build_id: str,
        inferred_quad_id: int,
        premise_quad_ids: Iterable[int],
        description: str = "",
        created_at: str | None = None,
    ) -> None:
        """Persist one inferred-quad provenance record and its minimal premises."""
        timestamp = created_at or _utc_now()
        with self._connection:
            self._connection.execute(
                "INSERT INTO inference_rules(rule_id, build_id, inferred_quad_id, origin, description, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (rule_id, build_id, inferred_quad_id, "inferred", description, timestamp),
            )
            self._connection.executemany(
                "INSERT INTO inference_premises(rule_id, inferred_quad_id, premise_quad_id, ordinal) "
                "VALUES(?,?,?,?)",
                ((rule_id, inferred_quad_id, premise_id, ordinal)
                 for ordinal, premise_id in enumerate(sorted(set(premise_quad_ids)))),
            )

    def set_meta(self, key: str, value: str) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT INTO meta(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )

    def add_build(
        self,
        *,
        build_id: str,
        schema_hash: str,
        generator_version: str,
        source_hash: str,
        parser_version: str,
        started_at: str,
        completed_at: str,
        status: str,
    ) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT INTO builds(build_id, schema_hash, generator_version, source_hash, parser_version, started_at, completed_at, status) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    build_id,
                    schema_hash,
                    generator_version,
                    source_hash,
                    parser_version,
                    started_at,
                    completed_at,
                    status,
                ),
            )
