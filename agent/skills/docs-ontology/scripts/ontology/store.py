"""Strict term/quad SQLite storage and atomic asserted-store builds."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from .atomic import atomic_replace_db
from .fts import FTSUnavailable, build_fts, build_schema_terms, fts5_trigram_available
from .model import GRAPH_ROWS, QUAD_INDEXES, GraphIRI, Quad, Section, Source, Term, unique_sources
from .schema import (
    Schema,
    build_id as schema_build_id,
    default_schema_data,
    schema_source_hash,
)
from .source import default_db_path, scan_sections
from .status import ValidationStatus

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
    full_id TEXT,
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
    full_id TEXT,
    file_hash TEXT NOT NULL,
    line_hash TEXT NOT NULL,
    source_hash TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS document_sections_fts USING fts5(
    path,
    title_path,
    full_id,
    body,
    content='document_sections',
    content_rowid='id',
    tokenize='trigram'
);

CREATE TABLE IF NOT EXISTS schema_terms(
    id INTEGER PRIMARY KEY,
    term_kind TEXT NOT NULL CHECK(term_kind IN ('class','property','behavior','axiom')),
    schema_id TEXT NOT NULL,
    full_id TEXT NOT NULL,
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


@dataclass(frozen=True)
class StoreBuildResult:
    status: ValidationStatus
    db_path: Path
    build_id: Optional[str]
    schema_hash: Optional[str]
    source_hash: Optional[str]
    source_count: int
    quad_count: int
    section_count: int
    messages: tuple = ()


def _key_description(triple: Any) -> str:
    try:
        return " ".join(item.n3() for item in triple)
    except Exception:
        return repr(triple)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _schema_data(schema: Any) -> Mapping[str, Any]:
    if isinstance(schema, Schema):
        return schema.data
    if hasattr(schema, "data") and isinstance(schema.data, Mapping):
        return schema.data
    if isinstance(schema, Mapping):
        return schema
    return {}


def _schema_hash(schema: Any) -> str:
    path = getattr(schema, "path", None)
    if path is not None and Path(path).is_file():
        return schema_source_hash(Path(path))
    data = _schema_data(schema)
    algorithm = str(data.get("build", {}).get("source_hash_algorithm", "sha256"))
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.new(algorithm, payload).hexdigest()


def _source_hash(sources: Iterable[Source]) -> str:
    values = sorted({source.source_hash for source in sources})
    return hashlib.sha256("\0".join(values).encode("utf-8")).hexdigest()


def _normalized_quad_count(quads: Iterable[Quad]) -> int:
    return len(
        {
            (quad.graph.value, quad.subject, quad.predicate, quad.object, quad.origin)
            for quad in quads
        }
    )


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
            "SELECT source_id, path, title_path, line_start, line_end, file_hash, line_hash, source_hash, full_id "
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
                source.full_id,
            )
            if tuple(existing) != expected:
                raise ValueError(f"source_id 冲突: {source.source_id}")
            return source
        with self._connection:
            self._connection.execute(
                "INSERT INTO sources(source_id, path, title_path, line_start, line_end, file_hash, line_hash, source_hash, full_id) "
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
                    source.full_id,
                ),
            )
        return source

    def add_section(self, section: Section) -> int:
        self.add_source(section.as_source())
        with self._connection:
            self._connection.execute(
                "INSERT INTO document_sections(source_id, path, title_path, line_start, line_end, body, full_id, file_hash, line_hash, source_hash) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET body=excluded.body",
                (
                    section.source_id,
                    section.path,
                    section.title_path,
                    section.line_start,
                    section.line_end,
                    section.body,
                    section.full_id,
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


def _scan_config_sections(config: Any) -> list:
    if isinstance(config, Mapping) and config.get("bundle") and not config.get("doc_root") and not config.get("doc_roots"):
        config = {
            "repo_root": Path(config.get("repo_root") or config.get("repo") or Path.cwd()),
            "doc_root": Path(config["bundle"]),
            "knowledge_root": Path(config["bundle"]) / "knowledge",
        }
    if isinstance(config, Mapping) and config.get("doc_roots"):
        repo = Path(config.get("repo_root", Path.cwd())).resolve()
        sections = []
        for doc_root in config["doc_roots"]:
            doc = Path(doc_root)
            if not doc.is_absolute():
                doc = repo / doc
            sections.extend(scan_sections({
                "repo_root": repo,
                "doc_root": doc,
                "knowledge_root": doc / "knowledge",
            }))
        return sorted(sections, key=lambda item: (item.path, item.line_start, item.line_end, item.source_id))
    return scan_sections(config)


def build_asserted_store(config: Any, schema: Any, sources: Iterable, db_path: Path, *, inferences: Iterable = (), build_id: Optional[str] = None) -> StoreBuildResult:
    """Build sections/sources/quads into a same-directory temporary database."""
    target = Path(db_path) if db_path is not None else default_db_path(config)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = _schema_data(schema)
    schema_hash = _schema_hash(schema)
    generator_version = str(data.get("build", {}).get("generator_version", "unknown"))
    source_items = list(sources)
    sections = _scan_config_sections(config)
    source_records = [section.as_source() for section in sections]
    quads = []
    for item in source_items:
        if isinstance(item, Source):
            source_records.append(item)
        elif isinstance(item, Section):
            source_records.append(item.as_source())
        elif isinstance(item, Quad):
            quads.append(item)
            source_records.extend(item.sources)
        else:
            raise TypeError(f"不支持的 source 输入: {type(item).__name__}")
    ordered_sources = unique_sources(source_records)
    aggregate_hash = _source_hash(ordered_sources)
    policy_data = data
    if not isinstance(policy_data.get("build"), Mapping) or "build_id" not in policy_data["build"]:
        policy_data = default_schema_data()
    generated_build_id = schema_build_id(policy_data, aggregate_hash)
    build_id = build_id or generated_build_id

    probe = sqlite3.connect(":memory:")
    try:
        available = fts5_trigram_available(probe)
    finally:
        probe.close()
    if not available:
        return StoreBuildResult(
            ValidationStatus.NOT_RUN,
            target,
            build_id,
            schema_hash,
            aggregate_hash,
            len(ordered_sources),
            _normalized_quad_count(quads),
            len(sections),
            ("FTS5 trigram tokenizer unavailable",),
        )

    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.tmp-",
        suffix=".sqlite3",
        dir=str(target.parent),
    )
    os.close(descriptor)
    temp_path = Path(temp_name)
    temp_path.unlink()
    started_at = _utc_now()
    store = None
    try:
        store = StrictStore(temp_path)
        store.initialize()
        for source in ordered_sources:
            store.add_source(source)
        for section in sections:
            store.add_section(section)
        quad_ids = {}
        for quad in quads:
            quad_id = store.add_quad(quad)
            quad_ids[(quad.graph.value, quad.subject, quad.predicate, quad.object, quad.origin)] = quad_id
        for record in inferences:
            target_quad = getattr(record, "target_quad", None)
            premise_quads = getattr(record, "premise_quads", ()) or ()
            if target_quad is None:
                raise ValueError("推理记录缺少 target_quad")
            target_key = (
                target_quad.graph.value,
                target_quad.subject,
                target_quad.predicate,
                target_quad.object,
                target_quad.origin,
            )
            if target_key not in quad_ids:
                raise ValueError("推理目标 quad 未持久化")
            premise_ids = []
            for premise_quad in premise_quads:
                premise_key = (
                    premise_quad.graph.value,
                    premise_quad.subject,
                    premise_quad.predicate,
                    premise_quad.object,
                    premise_quad.origin,
                )
                if premise_key not in quad_ids:
                    raise ValueError("推理前提 quad 未持久化")
                premise_ids.append(quad_ids[premise_key])
            if not premise_ids:
                raise ValueError("推理记录缺少 premise_quads")
            store.add_inference_record(
                rule_id=record.rule_id,
                build_id=build_id,
                inferred_quad_id=quad_ids[target_key],
                premise_quad_ids=premise_ids,
                description=_key_description(record.triple),
            )
        persisted_quad_count = int(
            store.connection.execute("SELECT COUNT(*) FROM quads").fetchone()[0]
        )
        build_fts(store.connection, sections)
        from .compose import ComposedSchema
        if isinstance(schema, ComposedSchema):
            schema_layers = (("meta", schema.meta.data), ("domain", schema.domain.data))
        else:
            schema_layers = (("meta", data),)
        build_schema_terms(store.connection, schema_layers)
        completed_at = _utc_now()
        store.add_build(
            build_id=build_id,
            schema_hash=schema_hash,
            generator_version=generator_version,
            source_hash=aggregate_hash,
            parser_version="1",
            started_at=started_at,
            completed_at=completed_at,
            status=ValidationStatus.PASS.value,
        )
        for key, value in {
            "schema_hash": schema_hash,
            "schema_version": str(data.get("schema_version", "unknown")),
            "generator_version": generator_version,
            "build_id": build_id,
            "source_hash": aggregate_hash,
            "build_status": ValidationStatus.PASS.value,
            "fts_tokenizer": "trigram",
            "fts_status": ValidationStatus.PASS.value,
        }.items():
            store.set_meta(key, value)
        store.close()
        store = None
        atomic_replace_db(temp_path, target)
        return StoreBuildResult(
            ValidationStatus.PASS,
            target,
            build_id,
            schema_hash,
            aggregate_hash,
            len(ordered_sources),
            persisted_quad_count,
            len(sections),
        )
    except FTSUnavailable as exc:
        if store is not None:
            store.close()
        if temp_path.exists():
            temp_path.unlink()
        return StoreBuildResult(
            ValidationStatus.NOT_RUN,
            target,
            build_id,
            schema_hash,
            aggregate_hash,
            len(ordered_sources),
            _normalized_quad_count(quads),
            len(sections),
            (str(exc),),
        )
    except Exception:
        if store is not None:
            store.close()
        if temp_path.exists():
            temp_path.unlink()
        raise
