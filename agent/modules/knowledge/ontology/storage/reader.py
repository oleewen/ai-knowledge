"""Read SQLite graphs through the public Storage API.

This module owns every read-side SQL statement against the storage schema.
Query and the CLI must not open private tables directly; they load graphs and
ask these helpers for provenance, sections, coverage and stats instead.
"""

from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Any, Mapping

from rdflib import BNode, Dataset, Literal, URIRef

from modules.knowledge.ontology.model.terms import GRAPH_ROWS

_GRAPH_NAMES = tuple(name for name, _iri in GRAPH_ROWS)


def open_readonly(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"知识索引不存在: {path}")
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _term(row: sqlite3.Row):
    kind = row["kind"]
    if kind == "iri":
        return URIRef(row["value"])
    if kind == "literal":
        datatype = URIRef(row["datatype"]) if row["datatype"] else None
        return Literal(row["value"], datatype=datatype, lang=row["language"] or None)
    return BNode(row["value"])


def load_dataset(connection: sqlite3.Connection, *, scope: str = "all") -> Dataset:
    # ``default_union`` makes a legal SP2 query without ``GRAPH`` read the union
    # of the four named graphs (spec §6.3).  Without it the default graph stays
    # empty and a no-GRAPH SELECT would return PASS with zero rows.
    dataset = Dataset(default_union=True)
    allowed = set(_GRAPH_NAMES) if scope == "all" else {scope}

    graph_rows = connection.execute("SELECT id, name, iri FROM graphs ORDER BY id").fetchall()
    graph_by_id = {}
    for row in graph_rows:
        if row["name"] not in allowed:
            continue
        dataset.graph(row["iri"])
        graph_by_id[int(row["id"])] = row["iri"]
    query = """
        SELECT q.graph_id,
               s.kind AS subject_kind, s.value AS subject_value, s.datatype AS subject_datatype, s.language AS subject_language,
               p.kind AS predicate_kind, p.value AS predicate_value, p.datatype AS predicate_datatype, p.language AS predicate_language,
               o.kind AS object_kind, o.value AS object_value, o.datatype AS object_datatype, o.language AS object_language
          FROM quads q
          JOIN terms s ON s.id=q.subject_id
          JOIN terms p ON p.id=q.predicate_id
          JOIN terms o ON o.id=q.object_id
         ORDER BY q.graph_id, s.value, p.value, o.value, q.origin, q.id
    """
    for row in connection.execute(query):
        graph_iri = graph_by_id.get(int(row["graph_id"]))
        if graph_iri is None:
            continue
        subject = _term({"kind": row["subject_kind"], "value": row["subject_value"], "datatype": row["subject_datatype"], "language": row["subject_language"]})
        predicate = _term({"kind": row["predicate_kind"], "value": row["predicate_value"], "datatype": row["predicate_datatype"], "language": row["predicate_language"]})
        obj = _term({"kind": row["object_kind"], "value": row["object_value"], "datatype": row["object_datatype"], "language": row["object_language"]})
        dataset.graph(graph_iri).add((subject, predicate, obj))
    return dataset


def _source_dict(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "source_id": row["source_id"],
        "path": row["path"],
        "title_path": row["title_path"],
        "line_start": int(row["line_start"]),
        "line_end": int(row["line_end"]),
        "id": row["entity_id"],
        "source_hash": row["source_hash"],
    }


def origin_map(connection: sqlite3.Connection) -> dict[tuple, str]:
    rows = connection.execute(
        """
        SELECT g.iri, s.value, p.value, o.value, q.origin
          FROM quads q
          JOIN graphs g ON g.id=q.graph_id
          JOIN terms s ON s.id=q.subject_id
          JOIN terms p ON p.id=q.predicate_id
          JOIN terms o ON o.id=q.object_id
         WHERE g.name IN ('asserted','inferred','federation')
         ORDER BY g.iri, s.value, p.value, o.value, q.origin
        """
    ).fetchall()
    output: dict[tuple, str] = {}
    for row in rows:
        output.setdefault(tuple(row), row[4])
    return output


def provenance_for_node(connection: sqlite3.Connection, node_key: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT s.source_id, s.path, s.title_path, s.line_start, s.line_end, s.entity_id, s.source_hash,
               g.name AS graph_name, q.origin
          FROM quads q
          JOIN terms subject_term ON subject_term.id=q.subject_id
          JOIN graphs g ON g.id=q.graph_id
          JOIN quad_sources qs ON qs.quad_id=q.id
          JOIN sources s ON s.source_id=qs.source_id
         WHERE subject_term.kind='iri' AND subject_term.value=?
           AND g.name IN ('asserted','inferred','federation')
         ORDER BY s.path, s.line_start, s.line_end, s.source_id, g.name, q.origin
        """,
        (node_key,),
    ).fetchall()
    merged: dict[str, dict[str, Any]] = {}
    for row in rows:
        entry = merged.get(row["source_id"])
        if entry is None:
            entry = _source_dict(row)
            entry["graphs"] = []
            entry["origins"] = []
            merged[row["source_id"]] = entry
        if row["graph_name"] not in entry["graphs"]:
            entry["graphs"].append(row["graph_name"])
        if row["origin"] not in entry["origins"]:
            entry["origins"].append(row["origin"])
    return sorted(merged.values(), key=lambda item: (item["path"], item["line_start"], item["line_end"], item["source_id"]))


def provenance_for_triple(
    connection: sqlite3.Connection,
    graph_name: str,
    subject: str,
    predicate: str,
    target: str,
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT s.source_id, s.path, s.title_path, s.line_start, s.line_end, s.entity_id, s.source_hash,
               g.name AS graph_name, q.origin
          FROM quads q
          JOIN graphs g ON g.id=q.graph_id
          JOIN terms subject_term ON subject_term.id=q.subject_id
          JOIN terms predicate_term ON predicate_term.id=q.predicate_id
          JOIN terms object_term ON object_term.id=q.object_id
          JOIN quad_sources qs ON qs.quad_id=q.id
          JOIN sources s ON s.source_id=qs.source_id
         WHERE g.name=? AND subject_term.value=? AND predicate_term.value=? AND object_term.value=?
         ORDER BY s.path, s.line_start, s.line_end, s.source_id, q.origin
        """,
        (graph_name, subject, predicate, target),
    ).fetchall()
    merged: dict[str, dict[str, Any]] = {}
    for row in rows:
        entry = merged.get(row["source_id"])
        if entry is None:
            entry = _source_dict(row)
            entry["graphs"] = [graph_name]
            entry["origins"] = []
            merged[row["source_id"]] = entry
        if row["origin"] not in entry["origins"]:
            entry["origins"].append(row["origin"])
    return sorted(merged.values(), key=lambda item: (item["path"], item["line_start"], item["line_end"], item["source_id"]))


def provenance_for_source(connection: sqlite3.Connection, source_id: str) -> list[dict[str, Any]]:
    row = connection.execute(
        "SELECT source_id, path, title_path, line_start, line_end, entity_id, source_hash FROM sources WHERE source_id=?",
        (source_id,),
    ).fetchone()
    if row is None:
        return []
    output = _source_dict(row)
    output["graphs"] = []
    output["origins"] = []
    return [output]


def sections_for_entity(connection: sqlite3.Connection, entity_id: str | None) -> list[dict[str, Any]]:
    if not entity_id:
        return []
    rows = connection.execute(
        """
        SELECT source_id, path, title_path, line_start, line_end, entity_id
          FROM document_sections
         WHERE entity_id=?
         ORDER BY path, line_start, line_end, source_id
        """,
        (entity_id,),
    ).fetchall()
    return [
        {
            "path": row["path"],
            "title_path": row["title_path"],
            "line_start": int(row["line_start"]),
            "line_end": int(row["line_end"]),
            "id": row["entity_id"],
            "source_id": row["source_id"],
        }
        for row in rows
    ]


def entity_section_exists(connection: sqlite3.Connection, entity_id: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM document_sections WHERE entity_id=? LIMIT 1",
        (entity_id,),
    ).fetchone()
    return row is not None


def search_body(connection: sqlite3.Connection, path: str, line_start: int, line_end: int) -> tuple[str, str] | None:
    stored = connection.execute(
        """
        SELECT body, source_id
          FROM document_sections
         WHERE path=? AND line_start=? AND line_end=?
         ORDER BY source_id
         LIMIT 1
        """,
        (path, line_start, line_end),
    ).fetchone()
    if stored is None:
        return None
    return stored["body"], stored["source_id"]


def graph_counts(connection: sqlite3.Connection) -> dict[str, int]:
    counts = {name: 0 for name in _GRAPH_NAMES}
    for row in connection.execute(
        "SELECT g.name, COUNT(*) AS count FROM graphs g LEFT JOIN quads q ON q.graph_id=g.id GROUP BY g.name ORDER BY g.name"
    ):
        counts[row["name"]] = int(row["count"])
    return counts


def read_meta(connection: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in connection.execute("SELECT key, value FROM meta ORDER BY key")}


def count_documents(connection: sqlite3.Connection) -> int:
    return int(connection.execute("SELECT COUNT(DISTINCT path) FROM document_sections").fetchone()[0])


def count_sections(connection: sqlite3.Connection) -> int:
    return int(connection.execute("SELECT COUNT(*) FROM document_sections").fetchone()[0])


def count_entities(connection: sqlite3.Connection, *, id_predicate: str) -> int:
    return int(
        connection.execute(
            """
            SELECT COUNT(DISTINCT q.subject_id)
              FROM quads q
              JOIN graphs g ON g.id=q.graph_id
              JOIN terms p ON p.id=q.predicate_id
             WHERE g.name='asserted' AND p.value=?
            """,
            (id_predicate,),
        ).fetchone()[0]
    )
