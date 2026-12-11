"""FTS5 trigram support for whitelisted document sections."""
from __future__ import annotations

import sqlite3
from typing import Iterable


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
