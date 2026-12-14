"""FTS5 trigram support for whitelisted document sections."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from typing import Any


class FTSUnavailable(RuntimeError):
    """Raised when SQLite cannot provide the required trigram tokenizer."""


def fts5_trigram_available(connection: sqlite3.Connection) -> bool:
    try:
        connection.execute(
            "CREATE VIRTUAL TABLE temp.ontology_trigram_probe "
            "USING fts5(value, tokenize='trigram')"
        )
        connection.execute("DROP TABLE temp.ontology_trigram_probe")
        return True
    except sqlite3.Error:
        try:
            connection.execute("DROP TABLE IF EXISTS temp.ontology_trigram_probe")
        except sqlite3.Error:
            pass
        return False


def require_fts5_trigram(connection: sqlite3.Connection) -> None:
    if not fts5_trigram_available(connection):
        raise FTSUnavailable("SQLite FTS5 trigram tokenizer unavailable")


def build_fts(connection: sqlite3.Connection, sections: Iterable) -> None:
    """Rebuild the external-content trigram index; never fall back to LIKE."""
    require_fts5_trigram(connection)
    list(sections)  # Materialize generators before entering the write transaction.
    with connection:
        connection.execute("INSERT INTO document_sections_fts(document_sections_fts) VALUES('rebuild')")


def _phrase(query: str) -> str:
    return '"' + query.replace('"', '""') + '"'


def search_sections(connection: sqlite3.Connection, query: str, limit: int = 20) -> list:
    if not query or limit < 1:
        return []
    require_fts5_trigram(connection)
    sql = """
        SELECT s.path, s.title_path, s.line_start, s.line_end, s.full_id,
               snippet(document_sections_fts, 3, '[', ']', '…', 24) AS snippet,
               bm25(document_sections_fts, 4.0, 2.0, 1.0, 1.0) AS score
          FROM document_sections_fts
          JOIN document_sections s ON s.id=document_sections_fts.rowid
         WHERE document_sections_fts MATCH ?
         ORDER BY score ASC, s.path ASC, s.line_start ASC
         LIMIT ?
    """
    rows = connection.execute(sql, (_phrase(query), limit)).fetchall()
    return [
        {
            "path": row[0],
            "title_path": row[1],
            "line_start": row[2],
            "line_end": row[3],
            "full_id": row[4],
            "snippet": row[5],
            "score": float(row[6]),
        }
        for row in rows
    ]


def _schema_rows(scope: str, data: Mapping[str, Any]) -> list[tuple[str, str, str, str, str]]:
    ontology_id = str(data.get("ontology_id") or f"ai-knowledge/{scope}-ontology")
    rows: list[tuple[str, str, str, str, str]] = []

    def add(term_kind: str, term_id: str, label: Any = None) -> None:
        if not isinstance(term_id, str) or not term_id:
            return
        display = str(label) if isinstance(label, str) and label else term_id
        full_id = f"{ontology_id}/{term_kind}/{term_id}"
        rows.append((term_kind, term_id, full_id, display, scope))

    classes = data.get("classes")
    if isinstance(classes, Mapping):
        for key, value in classes.items():
            if not isinstance(value, Mapping):
                continue
            if key == "types":
                continue
            add("class", str(key), value.get("label"))
        for item in classes.get("types", []) if isinstance(classes.get("types"), list) else []:
            if isinstance(item, Mapping):
                add("class", str(item.get("hierarchy") or item.get("type") or ""), item.get("label") or item.get("type"))

    properties = data.get("properties")
    if isinstance(properties, Mapping):
        for group in ("meta", "data", "relations"):
            values = properties.get(group)
            if not isinstance(values, Mapping):
                continue
            for key, value in values.items():
                add("property", str(key), value.get("label") if isinstance(value, Mapping) else None)

    for section, kind in (("behaviors", "behavior"), ("axioms", "axiom")):
        values = data.get(section)
        if not isinstance(values, Mapping):
            continue
        for key, value in values.items():
            add(kind, str(key), value.get("label") if isinstance(value, Mapping) else None)
    return rows


def build_schema_terms(connection: sqlite3.Connection, layers: Iterable[tuple[str, Mapping[str, Any]]]) -> None:
    """Rebuild schema-term FTS independently from Markdown sections."""
    require_fts5_trigram(connection)
    rows = []
    for scope, data in layers:
        rows.extend(_schema_rows(scope, data))
    rows = sorted(set(rows), key=lambda item: (item[4], item[0], item[1]))
    with connection:
        connection.execute("DELETE FROM schema_terms")
        connection.executemany(
            "INSERT INTO schema_terms(term_kind, schema_id, full_id, label, ontology_scope) VALUES(?,?,?,?,?)",
            rows,
        )
        connection.execute("INSERT INTO schema_terms_fts(schema_terms_fts) VALUES('rebuild')")


def search_schema_terms(connection: sqlite3.Connection, query: str, limit: int = 20) -> list:
    if not query or limit < 1:
        return []
    require_fts5_trigram(connection)
    sql = """
        SELECT t.schema_id, t.ontology_scope, t.term_kind, t.full_id, t.label,
               snippet(schema_terms_fts, 1, '[', ']', '…', 24) AS snippet,
               bm25(schema_terms_fts, 2.0, 1.0) AS score
          FROM schema_terms_fts
          JOIN schema_terms t ON t.id=schema_terms_fts.rowid
         WHERE schema_terms_fts MATCH ?
         ORDER BY score ASC, t.ontology_scope ASC, t.term_kind ASC, t.schema_id ASC
         LIMIT ?
    """
    rows = connection.execute(sql, (_phrase(query), limit)).fetchall()
    return [
        {
            "schema_id": row[0],
            "ontology_scope": row[1],
            "term_kind": row[2],
            "full_id": row[3],
            "label": row[4],
            "snippet": row[5],
            "score": float(row[6]),
        }
        for row in rows
    ]
