"""Search a built okf-index SQLite database.

The query path deliberately keeps every user value in SQLite parameters. FTS5
is used only when every whitespace token is at least three Unicode characters;
the trigram tokenizer cannot serve one- and two-character tokens, so any such
token switches the whole query to a parameterized ``LIKE`` fallback.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from okf_index.config import IndexConfig

SNIPPET_LIMIT = 160
_ELLIPSIS = "..."


@dataclass(frozen=True)
class SearchHit:
    node_key: str | None
    id: str | None
    full_id: str | None
    path: str
    type: str | None
    title: str
    description: str | None
    snippet: str
    score: float
    kind: str


def _fts_expression(query: str) -> str:
    """Return a safe FTS5 expression for a natural-language query.

    The whole normalized phrase is included, with each long term as an OR
    clause to preserve useful multi-term recall.
    """
    terms = [term for term in query.split() if term]
    if not terms:
        return '""'
    phrase = " ".join(terms)
    expressions = ['"%s"' % phrase.replace('"', '""')]
    seen = {expressions[0]}
    for term in terms:
        quoted = '"%s"' % term.replace('"', '""')
        if quoted not in seen:
            seen.add(quoted)
            expressions.append(quoted)
    return " OR ".join(expressions)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _tokens(query: str) -> list[str]:
    return [token for token in query.split() if token]


def _uses_like_fallback(query: str) -> bool:
    return any(len(token) < 3 for token in _tokens(query))


def _candidate_rows(
    con: sqlite3.Connection,
    query: str,
    type_filter: str | None,
    tag_filter: str | None,
) -> list[sqlite3.Row]:
    if not _uses_like_fallback(query):
        sql = """
WITH fts_matches AS (
    SELECT rowid AS doc_id, bm25(documents_fts) AS rank
    FROM documents_fts
    WHERE documents_fts MATCH ?
)
SELECT d.id AS doc_id, d.path, d.kind, d.type, d.title, d.description,
       d.tags_json, d.body,
       e.node_key, e.id AS entity_id, e.full_id,
       f.rank AS fts_rank
FROM documents AS d
LEFT JOIN entities AS e
       ON e.node_key IN (
           d.layer || ':' || d.path,
           d.layer || ':knowledge/' || d.path
       )
LEFT JOIN fts_matches AS f
       ON f.doc_id = d.id
WHERE (
       f.doc_id IS NOT NULL
       OR e.id = ? COLLATE NOCASE
       OR d.title = ? COLLATE NOCASE
       OR d.title LIKE (? || '%') ESCAPE '\\'
       OR EXISTS (
           SELECT 1 FROM json_each(d.tags_json) AS tag
           WHERE tag.value = ? COLLATE NOCASE
       )
)
"""
        params: list[object] = [
            _fts_expression(query),
            query,
            query,
            _escape_like(query),
            query,
        ]
    else:
        match_terms = [query, *_tokens(query)]
        like_clauses: list[str] = []
        like_params: list[object] = []
        for term in match_terms:
            escaped = _escape_like(term)
            like_clauses.append(
                "(COALESCE(d.title, '') LIKE '%' || ? || '%' ESCAPE '\\' "
                "OR COALESCE(d.description, '') LIKE '%' || ? || '%' ESCAPE '\\' "
                "OR COALESCE(d.body, '') LIKE '%' || ? || '%' ESCAPE '\\')"
            )
            like_params.extend((escaped, escaped, escaped))
        escaped = _escape_like(query)
        sql = """
SELECT d.id AS doc_id, d.path, d.kind, d.type, d.title, d.description,
       d.tags_json, d.body,
       e.node_key, e.id AS entity_id, e.full_id,
       NULL AS fts_rank
FROM documents AS d
LEFT JOIN entities AS e
       ON e.node_key IN (
           d.layer || ':' || d.path,
           d.layer || ':knowledge/' || d.path
       )
WHERE (
       __LIKE_CLAUSES__
       OR e.id = ? COLLATE NOCASE
       OR d.title = ? COLLATE NOCASE
       OR d.title LIKE (? || '%') ESCAPE '\\'
       OR EXISTS (
           SELECT 1 FROM json_each(d.tags_json) AS tag
           WHERE tag.value = ? COLLATE NOCASE
       )
)
""".replace("__LIKE_CLAUSES__", " OR ".join(like_clauses))
        params = [*like_params, query, query, escaped, query]

    if type_filter is not None:
        sql += "\n   AND d.type = ? COLLATE NOCASE"
        params.append(type_filter)
    if tag_filter is not None:
        sql += """
   AND EXISTS (
       SELECT 1 FROM json_each(d.tags_json) AS filter_tag
       WHERE filter_tag.value = ? COLLATE NOCASE
   )"""
        params.append(tag_filter)

    return list(con.execute(sql, tuple(params)).fetchall())


def _tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _display_title(title: str | None, body: str, path: str) -> str:
    if title:
        return title
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if heading:
                return heading
    return Path(path).stem


def _first_match_distance(query: str, title: str | None, description: str | None, body: str | None) -> float | None:
    needles = list(dict.fromkeys(value.casefold() for value in [query, *_tokens(query)] if value))
    distances: list[float] = []
    for value in (title, description, body):
        if not value:
            continue
        folded = value.casefold()
        for needle in needles:
            position = folded.find(needle)
            if position >= 0:
                distances.append(float(position))
    return min(distances) if distances else None


def _lexical_score(row: sqlite3.Row, query: str) -> float:
    distance = _first_match_distance(
        query,
        row["title"],
        row["description"],
        row["body"],
    )
    if distance is None:
        rank = row["fts_rank"]
        if rank is not None:
            distance = max(0.0, -float(rank))
    if distance is None:
        return 0.0
    return 500.0 - distance


def _score(row: sqlite3.Row, query: str) -> float:
    folded = query.casefold()
    entity_id = row["entity_id"]
    if entity_id and str(entity_id).casefold() == folded:
        return 1000.0

    title = row["title"] or ""
    title_folded = title.casefold()
    score = 0.0

    if title_folded == folded:
        score = 900.0
    if any(tag.casefold() == folded for tag in _tags(row["tags_json"])):
        score = max(score, 800.0)
    if title_folded.startswith(folded):
        score = max(score, 700.0)

    return max(score, _lexical_score(row, query))


def _strip_markdown(line: str) -> str:
    text = re.sub(r"<!--.*?-->", "", line)
    text = re.sub(r"^\s{0,3}(?:#{1,6}|>|[-+*]|\d+\.)\s+", "", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"~~(.+?)~~", r"\1", text)
    text = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", text)
    text = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _truncate(text: str) -> str:
    if len(text) <= SNIPPET_LIMIT:
        return text
    cut = text[: SNIPPET_LIMIT - len(_ELLIPSIS)]
    boundary = cut.rfind(" ")
    if boundary >= 100:
        cut = cut[:boundary].rstrip()
    return cut + _ELLIPSIS


def _matching_terms(query: str) -> list[str]:
    values = [query]
    values.extend(query.split())
    seen: set[str] = set()
    terms: list[str] = []
    for value in values:
        folded = value.casefold()
        if folded and folded not in seen:
            seen.add(folded)
            terms.append(folded)
    return terms


def _snippet(
    body: str,
    query: str,
    title: str,
    description: str | None,
) -> str:
    terms = _matching_terms(query)
    lines = body.splitlines()

    for line in lines:
        raw = line.strip()
        if not raw:
            continue
        folded = raw.casefold()
        if any(term in folded for term in terms):
            cleaned = _strip_markdown(raw)
            if cleaned:
                return _truncate(cleaned)

    for line in lines:
        cleaned = _strip_markdown(line.strip())
        if cleaned:
            return _truncate(cleaned)

    fallback = _strip_markdown(description or "") or _strip_markdown(title)
    return _truncate(fallback)


def _hit(row: sqlite3.Row, query: str, full: bool) -> SearchHit:
    body = row["body"] or ""
    title = _display_title(row["title"], body, row["path"])
    description = row["description"]
    return SearchHit(
        node_key=row["node_key"],
        id=row["entity_id"],
        full_id=row["full_id"],
        path=row["path"],
        type=row["type"],
        title=title,
        description=description,
        snippet=body if full else _snippet(body, query, title, description),
        score=_score(row, query),
        kind=row["kind"],
    )


def search(
    config: IndexConfig,
    query: str,
    limit: int = 10,
    type_filter: str | None = None,
    tag_filter: str | None = None,
    full: bool = False,
) -> list[SearchHit]:
    """Search the fixed derived index and return ranked hits.

    Query text, filters and SQLite patterns are bound parameters. A positive
    ``limit`` is applied after deterministic relevance ordering.
    """
    query = query.strip()
    if not query or limit <= 0:
        return []
    if not config.index_db.is_file():
        raise FileNotFoundError("索引不存在: %s" % config.index_db)

    con = sqlite3.connect(str(config.index_db))
    con.row_factory = sqlite3.Row
    try:
        rows = _candidate_rows(con, query, type_filter, tag_filter)
    finally:
        con.close()

    hits = [_hit(row, query, full) for row in rows]
    hits.sort(key=lambda hit: (-hit.score, hit.path))
    return hits[:limit]


__all__ = ["SearchHit", "search"]
