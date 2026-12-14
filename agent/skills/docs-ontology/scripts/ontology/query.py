"""Read-only query facade over the strict ontology SQLite index.

SQLite remains a derived index.  This module loads its named quads into an
RDFLib Dataset on demand, keeps identity resolution fail-closed, and returns
deterministic result objects for the unified CLI.
"""
from __future__ import annotations

import json
import sqlite3
import sys

from collections import defaultdict, deque

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence

from rdflib import BNode, Dataset, Literal, URIRef
from rdflib.namespace import RDF, RDFS

from .errors import UnsupportedRequestError
from .fts import FTSUnavailable, search_schema_terms, search_sections

_TOOLS_DIR = Path(__file__).resolve().parents[5] / "agent/scripts/tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from knowledge_validation.trust_v2 import (  # noqa: E402
    aggregate_status as _trust_aggregate,
    score_entity as _score_entity,
)


from .graph import AK
from .model import GRAPH_ROWS, GraphIRI
from .source import default_db_path

PASS = "PASS"
NOT_FOUND = "NOT_FOUND"
AMBIGUOUS = "AMBIGUOUS"
UNVERIFIED = "UNVERIFIED"
UNSUPPORTED = "UNSUPPORTED"

_GRAPH_NAMES = tuple(name for name, _iri in GRAPH_ROWS)
_QUERY_GRAPH_NAMES = ("meta", "domain", "asserted", "inferred", "federation")
_METADATA_PREDICATES = frozenset({
    RDF.type,
    AK.id,
    AK.fullId,
    AK.type,
    AK.title,
    AK.description,
    AK.timestamp,
    AK.perspective,
    AK.layerRank,
    AK.level,
    AK.domainClass,
    AK.metaClass,
    AK.hierarchy,
    AK.tags,
})


_TRUST_STATUSES = frozenset({"PASS", "UNVERIFIED", "FAIL", "NOT_RUN", "NOT_APPLICABLE", "LAYER_CROSS"})
_OFFICIAL_TIER = "unverified"
_REFERENCE_STATUS = "NOT_RUN"


def _known_trust_status(value: Any) -> str:
    text = str(value or "")
    return text if text in _TRUST_STATUSES else "UNVERIFIED"


def _trust_now(config: Any) -> Optional[Any]:
    values = _normalized_config(config)
    now = values.get("now") or values.get("trust_now")
    if isinstance(now, str):
        from datetime import datetime

        text = now[:-1] + "+00:00" if now.endswith("Z") else now
        return datetime.fromisoformat(text)
    return now


def _unresolved_host_status(config: Any) -> str:
    """Read ``identity.unresolved_host_status`` from the machine schema."""
    values = _normalized_config(config)
    path = values.get("schema_path")
    try:
        if path and Path(path).is_file():
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        else:
            from .schema import default_schema_data

            data = default_schema_data()
        status = data.get("identity", {}).get("unresolved_host_status")
    except (OSError, UnicodeError, ValueError):
        status = None
    return str(status) if status else UNVERIFIED


def _trust_v2(identity_status: Any, relation_status: Any, timestamp: Any, now: Any = None) -> dict[str, Any]:

    """Return the shared ``ai-knowledge/trust-v2`` result fields."""
    value = _score_entity(
        _known_trust_status(identity_status),
        _known_trust_status(relation_status),
        _REFERENCE_STATUS,
        str(timestamp) if timestamp not in (None, "") else None,
        _OFFICIAL_TIER,
        now=now,
    )
    return {
        "score": value.score,
        "label": value.label,
        "basis": dict(value.basis),
        "formula": value.formula,
        "official_trust_tier": value.official_trust_tier,
    }


def _value(config: Any, *names: str, default: Any = None) -> Any:

    for name in names:
        if isinstance(config, Mapping) and name in config:
            return config[name]
        if not isinstance(config, Mapping) and hasattr(config, name):
            return getattr(config, name)
    return default


def _normalized_config(config: Any) -> dict[str, Any]:
    if isinstance(config, Mapping):
        return dict(config)
    if isinstance(config, (str, Path)):
        return {"doc_root": Path(config), "repo_root": Path(config).parent}
    return {}


def _doc_root(config: Any) -> Optional[Path]:
    values = _normalized_config(config)
    for key in ("doc_root", "docs_dir", "bundle"):
        value = values.get(key)
        if value:
            return Path(value).expanduser()
    roots = values.get("doc_roots")
    if roots:
        return Path(next(iter(roots))).expanduser()
    if isinstance(config, (str, Path)):
        return Path(config).expanduser()
    return None


def database_path(config: Any) -> Path:
    """Resolve the explicit shadow path or ``{DOC_DIR}/.knowledge-index/...``."""
    values = _normalized_config(config)
    explicit = values.get("db_path") or values.get("database_path")
    if explicit:
        return Path(explicit).expanduser()
    root = _doc_root(config)
    if root is not None:
        return root / ".knowledge-index" / "knowledge.sqlite3"
    return default_db_path(values)


def _connect(config: Any) -> sqlite3.Connection:
    path = database_path(config)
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


def load_dataset(config: Any) -> Dataset:
    """Load strict SQLite quads into the requested named graph scope."""
    connection = _connect(config)
    try:
        scope = str(_value(config, "scope", default="all") or "all")
        return _load_dataset(connection, scope=scope)
    finally:
        connection.close()


def _load_dataset(connection: sqlite3.Connection, *, scope: str = "all") -> Dataset:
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


def _tbox_graphs(dataset: Dataset) -> tuple[tuple[str, Any], ...]:
    output = []
    for name, graph_iri in (
        ("meta", GraphIRI.META.value),
        ("domain", GraphIRI.DOMAIN.value),
        ("ontology", GraphIRI.ONTOLOGY.value),
    ):
        graph = dataset.graph(graph_iri)
        if any(graph.triples((None, None, None))):
            output.append((name, graph))
    return tuple(output)


def _record_from_graph(dataset: Dataset, node: URIRef) -> dict[str, Any]:
    asserted = dataset.graph(GraphIRI.ASSERTED.value)
    full_ids = sorted(str(value) for value in asserted.objects(node, AK.fullId))
    legacy_ids = sorted(str(value) for value in asserted.objects(node, AK.id))
    titles = sorted(str(value) for value in asserted.objects(node, AK.title))
    descriptions = sorted(str(value) for value in asserted.objects(node, AK.description))
    display_types = sorted(str(value) for value in asserted.objects(node, AK.type))
    timestamps = sorted(str(value) for value in asserted.objects(node, AK.timestamp))
    tags = sorted({str(value) for value in asserted.objects(node, AK.tags)})
    rdf_types = sorted(str(value) for value in asserted.objects(node, RDF.type))
    explicit_meta_class = sorted(str(value) for value in asserted.objects(node, AK.metaClass))
    explicit_domain_class = sorted(str(value) for value in asserted.objects(node, AK.domainClass))
    explicit_hierarchy = sorted(str(value) for value in asserted.objects(node, AK.hierarchy))
    meta_classes = [
        value for value in rdf_types
        if value.startswith(str(AK)) and value != str(AK.Entity)
    ]
    domain_classes = [
        value for value in rdf_types
        if value.startswith("urn:ai-knowledge:domain:")
    ]
    meta_class = explicit_meta_class[0] if explicit_meta_class else (meta_classes[0] if meta_classes else None)
    hierarchy = explicit_hierarchy[0] if explicit_hierarchy else None
    if hierarchy is None and meta_class:
        hierarchy = meta_class.rsplit("#", 1)[-1].rsplit("/", 1)[-1]
    return {
        "node_key": str(node),
        "full_id": full_ids[0] if full_ids else None,
        "all_full_ids": tuple(full_ids),
        "id": legacy_ids[0] if legacy_ids else (full_ids[0].rsplit("/", 1)[-1] if full_ids else None),
        "type": display_types[0] if display_types else None,
        "title": titles[0] if titles else None,
        "description": descriptions[0] if descriptions else None,
        "timestamp": timestamps[0] if timestamps else None,
        "tags": tags,
        "types": rdf_types,
        "meta_class": meta_class,
        "domain_class": explicit_domain_class[0] if explicit_domain_class else (domain_classes[0] if domain_classes else None),
        "hierarchy": hierarchy,
    }


def _records(dataset: Dataset) -> dict[str, dict[str, Any]]:
    asserted = dataset.graph(GraphIRI.ASSERTED.value)
    nodes = sorted({subject for subject in asserted.subjects(AK.fullId, None) if isinstance(subject, URIRef)}, key=str)
    return {str(node): _record_from_graph(dataset, node) for node in nodes}


def _records_by_full_id(records: Mapping[str, Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    output = {}
    for record in records.values():
        for full_id in record.get("all_full_ids") or ():
            output[full_id] = record
    return output


def _origin_map(connection: sqlite3.Connection) -> dict[tuple[str, str, str, str], str]:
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
    output = {}
    for row in rows:
        output.setdefault(tuple(row), row[4])
    return output


def _source_dict(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "source_id": row["source_id"],
        "path": row["path"],
        "title_path": row["title_path"],
        "line_start": int(row["line_start"]),
        "line_end": int(row["line_end"]),
        "full_id": row["full_id"],
        "source_hash": row["source_hash"],
    }


def _provenance_for_node(connection: sqlite3.Connection, node_key: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT s.source_id, s.path, s.title_path, s.line_start, s.line_end, s.full_id, s.source_hash,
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


def _provenance_for_triple(
    connection: sqlite3.Connection,
    graph_name: str,
    source: URIRef,
    predicate: URIRef,
    target: URIRef,
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT s.source_id, s.path, s.title_path, s.line_start, s.line_end, s.full_id, s.source_hash,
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
        (graph_name, str(source), str(predicate), str(target)),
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


def _provenance_for_source(connection: sqlite3.Connection, source_id: str) -> list[dict[str, Any]]:
    row = connection.execute(
        "SELECT source_id, path, title_path, line_start, line_end, full_id, source_hash FROM sources WHERE source_id=?",
        (source_id,),
    ).fetchone()
    if row is None:
        return []
    output = _source_dict(row)
    output["graphs"] = []
    output["origins"] = []
    return [output]


def _sections_for_full_id(connection: sqlite3.Connection, full_id: Optional[str]) -> list[dict[str, Any]]:
    if not full_id:
        return []
    rows = connection.execute(
        """
        SELECT source_id, path, title_path, line_start, line_end, full_id
          FROM document_sections
         WHERE full_id=?
         ORDER BY path, line_start, line_end, source_id
        """,
        (full_id,),
    ).fetchall()
    return [
        {
            "path": row["path"],
            "title_path": row["title_path"],
            "line_start": int(row["line_start"]),
            "line_end": int(row["line_end"]),
            "full_id": row["full_id"],
            "source_id": row["source_id"],
        }
        for row in rows
    ]


def _coverage(connection: sqlite3.Connection, config: Any, dataset: Optional[Dataset] = None) -> dict[str, Any]:
    counts = {name: 0 for name in _GRAPH_NAMES}
    for row in connection.execute("SELECT g.name, COUNT(*) AS count FROM graphs g LEFT JOIN quads q ON q.graph_id=g.id GROUP BY g.name ORDER BY g.name"):
        counts[row["name"]] = int(row["count"])
    meta = {row["key"]: row["value"] for row in connection.execute("SELECT key, value FROM meta ORDER BY key")}
    federation_count = counts.get("federation", 0)
    federation_status = "PASS" if federation_count else "NOT_APPLICABLE"
    return {
        "database": str(database_path(config)),
        "graphs": list(_GRAPH_NAMES),
        "counts": counts,
        "build_status": meta.get("build_status", "UNVERIFIED"),
        "fts": {
            "status": meta.get("fts_status", "UNVERIFIED"),
            "tokenizer": meta.get("fts_tokenizer", "trigram"),
            "whitelist": ["knowledge/**/*.md", "DESIGN.md", "INDEX-GUIDE.md"],
        },
        "federation": {"status": federation_status, "count": federation_count},
    }


class _Context:
    def __init__(self, config: Any):
        self.config = _normalized_config(config)
        self.db_path = database_path(config)
        self.connection = _connect(config)
        scope = str(_value(config, "scope", default="all") or "all")
        self.dataset = _load_dataset(self.connection, scope=scope)
        self.records = _records(self.dataset)
        self.by_full_id = _records_by_full_id(self.records)
        self.origins = _origin_map(self.connection)
        self.coverage = _coverage(self.connection, config, self.dataset)
        self.trust_now = _trust_now(config)


    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "_Context":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


@dataclass(frozen=True)
class BehaviorRef:
    """One TBox behavior declaration associated with a class."""

    behavior_id: str
    owner_class: str
    label: Optional[str] = None
    kind: Optional[str] = None
    graph: str = "ontology"

    def to_payload(self) -> dict[str, Any]:
        return {
            "behavior_id": self.behavior_id,
            "label": self.label,
            "owner_class": self.owner_class,
            "kind": self.kind,
            "graph": self.graph,
        }


def _term_keys(value: Any) -> frozenset[str]:
    """Return the full term text and its local name for class matching."""
    text = str(value)
    keys = {text}
    if "#" in text:
        keys.add(text.rsplit("#", 1)[-1])
    return frozenset(keys)


def _local_name(value: Any) -> str:
    """Return the local name of one IRI-like term."""
    return str(value).rsplit("#", 1)[-1]


def _first(graph: Any, node: Any, predicate: Any) -> Optional[str]:
    values = sorted(str(value) for value in graph.objects(node, predicate))
    return values[0] if values else None


def _behavior_index(dataset: Dataset) -> dict[str, dict[str, BehaviorRef]]:
    """Index TBox behavior declarations by every owner class key."""
    index: dict[str, dict[str, BehaviorRef]] = defaultdict(dict)
    for graph_name, graph in _tbox_graphs(dataset):
        nodes = sorted({subject for subject in graph.subjects(RDF.type, AK.Behavior)}, key=str)
        for node in nodes:
            owners = sorted(str(value) for value in graph.objects(node, AK.ownerClass))
            if not owners:
                continue
            ids = sorted(str(value) for value in graph.objects(node, AK.behaviorId))
            labels = sorted(str(value) for value in graph.objects(node, RDFS.label))
            kinds = sorted(str(value) for value in graph.objects(node, AK.kind))
            behavior_id = ids[0] if ids else str(node).rsplit("/", 1)[-1]
            ref = BehaviorRef(
                behavior_id=behavior_id,
                owner_class=owners[0].rsplit("#", 1)[-1],
                label=labels[0] if labels else None,
                kind=kinds[0] if kinds else None,
                graph=graph_name,
            )
            for owner in owners:
                for key in _term_keys(owner):
                    index[key].setdefault(behavior_id, ref)
    return index


def behaviors_for(class_id: str, dataset: Dataset) -> tuple[BehaviorRef, ...]:
    """Return behavior declarations whose ``owner_class`` matches ``class_id``.

    Association lives here, not in the graph projection: ``graph.py`` writes the
    TBox triples and this facade reads them back for one entity.
    """
    return _behaviors_for_keys(_behavior_index(dataset), _term_keys(class_id))


def _behaviors_for_keys(index: Mapping[str, Mapping[str, BehaviorRef]], keys: Iterable[str]) -> tuple[BehaviorRef, ...]:
    refs: dict[str, BehaviorRef] = {}
    for key in keys:
        for behavior_id, ref in index.get(key, {}).items():
            refs.setdefault(behavior_id, ref)
    return tuple(refs[behavior_id] for behavior_id in sorted(refs))


def _class_ids_for_node(dataset: Dataset, node_key: str) -> set[str]:
    """Return the class IDs one asserted entity node declares."""
    asserted = dataset.graph(GraphIRI.ASSERTED.value)
    node = URIRef(node_key)
    keys: set[str] = set()
    for _subject, _predicate, value in asserted.triples((node, RDF.type, None)):
        keys |= _term_keys(value)
    for _subject, _predicate, value in asserted.triples((node, AK.type, None)):
        keys |= _term_keys(value)
    return keys


def _behaviors_for_node(context: _Context, node_key: str) -> list[dict[str, Any]]:
    index = _behavior_index(context.dataset)
    refs = _behaviors_for_keys(index, sorted(_class_ids_for_node(context.dataset, node_key)))
    return [ref.to_payload() for ref in refs]


@dataclass(frozen=True)
class AxiomRef:
    """One TBox axiom declaration associated with a class."""

    axiom_id: str
    kind: str
    subject: str
    object: str
    scope: str
    source: Optional[str] = None
    rule_id: Optional[str] = None
    derived: bool = False
    graph: str = "ontology"
    matched_as: str = "subject"

    def to_payload(self) -> dict[str, Any]:
        return {
            "axiom_id": self.axiom_id,
            "kind": self.kind,
            "subject": self.subject,
            "object": self.object,
            "scope": self.scope,
            "source": self.source,
            "rule_id": self.rule_id,
            "derived": self.derived,
            "graph": self.graph,
            "matched_as": self.matched_as,
        }


def _axiom_index(dataset: Dataset) -> tuple[dict[str, AxiomRef], dict[str, dict[str, set[str]]]]:
    """Index TBox axiom declarations by every subject/object class key."""
    refs: dict[str, AxiomRef] = {}
    index: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for graph_name, graph in _tbox_graphs(dataset):
        nodes = sorted({subject for subject in graph.subjects(RDF.type, AK.Axiom)}, key=str)
        for node in nodes:
            subjects = sorted(str(value) for value in graph.objects(node, AK.subject))
            objects = sorted(str(value) for value in graph.objects(node, AK.object))
            if not subjects or not objects:
                continue
            axiom_id = _first(graph, node, AK.axiomId) or str(node).rsplit("/", 1)[-1]
            derived = (_first(graph, node, AK.derived) or "").lower() == "true"
            refs[axiom_id] = AxiomRef(
                axiom_id=axiom_id,
                kind=_first(graph, node, AK.kind) or "",
                subject=_local_name(subjects[0]),
                object=_local_name(objects[0]),
                scope=_first(graph, node, AK.scope) or "",
                source=_first(graph, node, AK.source),
                rule_id=_first(graph, node, AK.ruleId),
                derived=derived,
                graph=graph_name,
            )
            for key in _term_keys(subjects[0]):
                index[key][axiom_id].add("subject")
            for key in _term_keys(objects[0]):
                index[key][axiom_id].add("object")
    return refs, index


def _axioms_for_keys(
    refs: Mapping[str, AxiomRef],
    index: Mapping[str, Mapping[str, set[str]]],
    keys: Iterable[str],
) -> tuple[AxiomRef, ...]:
    matched: dict[str, set[str]] = {}
    for key in keys:
        for axiom_id, sides in index.get(key, {}).items():
            matched.setdefault(axiom_id, set()).update(sides)
    values = []
    for axiom_id in sorted(matched):
        sides = matched[axiom_id]
        matched_as = "both" if len(sides) > 1 else sorted(sides)[0]
        values.append(replace(refs[axiom_id], matched_as=matched_as))
    return tuple(values)


def axioms_for(class_id: str, dataset: Dataset) -> tuple[AxiomRef, ...]:
    """Return axiom declarations whose subject or object matches ``class_id``."""
    refs, index = _axiom_index(dataset)
    return _axioms_for_keys(refs, index, _term_keys(class_id))


def _axioms_for_node(context: _Context, node_key: str) -> list[dict[str, Any]]:
    refs, index = _axiom_index(context.dataset)
    found = _axioms_for_keys(refs, index, sorted(_class_ids_for_node(context.dataset, node_key)))
    return [ref.to_payload() for ref in found]


def _error(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _payload(status: str, command: str, query: Any, results: Sequence[Any], coverage: Mapping[str, Any], errors: Sequence[Any]) -> dict[str, Any]:
    return {
        "status": status,
        "command": command,
        "query": query,
        "results": list(results),
        "coverage": dict(coverage),
        "errors": list(errors),
    }


@dataclass
class QueryResult:
    status: str
    command: str
    query: Any
    results: list[Any]
    coverage: dict[str, Any]
    errors: list[Any] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        return _payload(self.status, self.command, self.query, self.results, self.coverage, self.errors)

    def payload(self) -> dict[str, Any]:
        return self.to_payload()


@dataclass
class SearchResult:
    status: str
    query: Any
    results: list[Any]
    coverage: dict[str, Any]
    errors: list[Any] = field(default_factory=list)
    command: str = "search"

    @property
    def hits(self) -> list[Any]:
        return self.results

    def to_payload(self) -> dict[str, Any]:
        return _payload(self.status, self.command, self.query, self.results, self.coverage, self.errors)

    def payload(self) -> dict[str, Any]:
        return self.to_payload()


@dataclass
class EntityResult:
    status: str
    query: Any
    results: list[Any]
    coverage: dict[str, Any]
    errors: list[Any] = field(default_factory=list)
    command: str = "entity"

    @property
    def found(self) -> bool:
        return self.status == PASS

    def to_payload(self) -> dict[str, Any]:
        return _payload(self.status, self.command, self.query, self.results, self.coverage, self.errors)

    def payload(self) -> dict[str, Any]:
        return self.to_payload()


@dataclass
class NeighborResult:
    status: str
    query: Any
    results: list[Any]
    coverage: dict[str, Any]
    nodes: list[Any]
    edges: list[Any]
    depth: int
    direction: str
    errors: list[Any] = field(default_factory=list)
    command: str = "neighbors"

    def to_payload(self) -> dict[str, Any]:
        summary = {
            "nodes": list(self.nodes),
            "edges": list(self.edges),
            "depth": self.depth,
            "direction": self.direction,
        }
        return _payload(self.status, self.command, self.query, [summary], self.coverage, self.errors)

    def payload(self) -> dict[str, Any]:
        return self.to_payload()


@dataclass
class PathResult:
    status: str
    query: Any
    results: list[Any]
    coverage: dict[str, Any]
    found: bool
    path: list[str]
    nodes: list[Any]
    edges: list[Any]
    max_depth: int
    errors: list[Any] = field(default_factory=list)
    command: str = "path"

    def to_payload(self) -> dict[str, Any]:
        summary = {
            "found": bool(self.found),
            "path": list(self.path),
            "nodes": list(self.nodes),
            "edges": list(self.edges),
            "max_depth": self.max_depth,
            "forward": True,
            "cycle_safe": True,
        }
        return _payload(self.status, self.command, self.query, [summary], self.coverage, self.errors)

    def payload(self) -> dict[str, Any]:
        return self.to_payload()


@dataclass
class StatsResult:
    status: str
    query: Any
    results: list[Any]
    coverage: dict[str, Any]
    documents: int
    sections: int
    entities: int
    edges: dict[str, int]
    errors: list[Any] = field(default_factory=list)
    command: str = "stats"

    def to_payload(self) -> dict[str, Any]:
        return _payload(self.status, self.command, self.query, self.results, self.coverage, self.errors)

    def payload(self) -> dict[str, Any]:
        return self.to_payload()


def _compatibility(config: Any) -> bool:
    values = _normalized_config(config)
    for key in ("compatibility_mode", "legacy_compatibility", "compatibility", "legacy_id_lookup"):
        if key in values:
            value = values[key]
            if isinstance(value, str):
                return value.strip().lower() not in {"", "0", "false", "no", "off", "disabled"}
            return bool(value)
    # Profile v2 explicitly enables legacy dual-read during migration.
    return True


def _clean_identity(identity: Any) -> str:
    value = str(identity).strip()
    if value.startswith("<") and value.endswith(">"):
        return value[1:-1]
    return value


def _lookup(context: _Context, identity: Any, compatibility: bool) -> tuple[Optional[str], list[str]]:
    wanted = _clean_identity(identity)
    if wanted in context.records:
        return "node_key", [wanted]
    full_ids = sorted(node for node, record in context.records.items() if wanted in (record.get("all_full_ids") or ()))
    if full_ids:
        return "full_id", full_ids
    if compatibility:
        legacy = sorted(node for node, record in context.records.items() if record.get("id") == wanted)
        if legacy:
            return "id", legacy
    return None, []


def _term_exists(context: _Context, identity: Any) -> bool:
    wanted = _clean_identity(identity)
    term = URIRef(wanted)
    for graph_name in _QUERY_GRAPH_NAMES:
        graph = context.dataset.graph(GraphIRI.__members__[graph_name.upper()].value)
        if any(graph.triples((term, None, None))) or any(graph.triples((None, None, term))):
            return True
    row = context.connection.execute("SELECT 1 FROM document_sections WHERE full_id=? LIMIT 1", (wanted,)).fetchone()
    return row is not None


def _in_federation(context: _Context, identity: Any) -> bool:
    value = _clean_identity(identity)
    if value.startswith("urn:ai-knowledge:entity:"):
        term = URIRef(value)
        federation = context.dataset.graph(GraphIRI.FEDERATION.value)
        return any(federation.triples((term, None, None))) or any(federation.triples((None, None, term)))
    return False


def _relation_status_for_node(context: _Context, node_key: Optional[str]) -> str:
    """Aggregate relation target statuses without building provenance rows."""
    if not node_key:
        return _trust_aggregate([])
    node = URIRef(node_key)
    statuses: list[str] = []
    for graph_name in _QUERY_GRAPH_NAMES:
        graph = context.dataset.graph(GraphIRI.__members__[graph_name.upper()].value)
        for source, predicate, target in graph.triples((node, None, None)):
            if predicate in _METADATA_PREDICATES or not isinstance(target, URIRef):
                continue
            statuses.append(PASS if str(target) in context.records else UNVERIFIED)
        for source, predicate, target in graph.triples((None, None, node)):
            if predicate in _METADATA_PREDICATES or not isinstance(source, URIRef):
                continue
            statuses.append(PASS if str(source) in context.records else UNVERIFIED)
    return _trust_aggregate([_known_trust_status(item) for item in statuses])


def _unresolved_payload(context: _Context, identity: Any) -> dict[str, Any]:

    value = _clean_identity(identity)
    sections = _sections_for_full_id(context.connection, value)
    path = sections[0]["path"] if sections else None
    title_path = sections[0]["title_path"] if sections else None
    line_start = sections[0]["line_start"] if sections else None
    line_end = sections[0]["line_end"] if sections else None
    full_id = value if sections else None
    federation = _in_federation(context, value)
    unresolved_status = _unresolved_host_status(context.config)
    return {
        "node_key": value if value.startswith("urn:ai-knowledge:entity:") else None,

        "id": full_id.rsplit("/", 1)[-1] if full_id else None,
        "full_id": full_id,
        "type": None,
        "title": None,
        "description": None,
        "timestamp": None,
        "path": path,
        "title_path": title_path,
        "line_start": line_start,
        "line_end": line_end,
        "types": [],
        "tags": [],
        "trust": {
            "status": unresolved_status,
            "identity": unresolved_status,
            "official_tier": "unverified",
            "missing_federation": federation,
            **_trust_v2(unresolved_status, _relation_status_for_node(context, None), None, now=context.trust_now),
        },


        "sections": sections,
        "relations": [],
        "behaviors": [],
        "axioms": [],
        "provenance": _provenance_for_node(context.connection, value),
    }


def _edge_origin(context: _Context, graph_name: str, source: URIRef, predicate: URIRef, target: URIRef) -> str:
    graph_iri = GraphIRI.__members__[graph_name.upper()].value
    return context.origins.get((graph_iri, str(source), str(predicate), str(target)), "asserted")


def _relation_payload(context: _Context, graph_name: str, source: URIRef, predicate: URIRef, target: URIRef) -> dict[str, Any]:
    source_record = context.records.get(str(source))
    target_record = context.records.get(str(target))
    target_status = PASS if target_record else UNVERIFIED
    return {
        "source_key": str(source),
        "verb": predicate.split("#")[-1],
        "predicate": str(predicate),
        "target_key": str(target),
        "target_id": target_record.get("id") if target_record else None,
        "target_full_id": target_record.get("full_id") if target_record else None,
        "graph": graph_name,
        "origin": _edge_origin(context, graph_name, source, predicate, target),
        "status": target_status,
        "provenance": _provenance_for_triple(context.connection, graph_name, source, predicate, target),
    }


def _relations_for_node(context: _Context, node_key: str) -> list[dict[str, Any]]:
    node = URIRef(node_key)
    output = []
    for graph_name in _QUERY_GRAPH_NAMES:
        graph = context.dataset.graph(GraphIRI.__members__[graph_name.upper()].value)
        for source, predicate, target in graph.triples((node, None, None)):
            if predicate not in _METADATA_PREDICATES and isinstance(target, URIRef):
                item = _relation_payload(context, graph_name, source, predicate, target)
                item["direction"] = "out"
                output.append(item)
        for source, predicate, target in graph.triples((None, None, node)):
            if predicate not in _METADATA_PREDICATES and isinstance(source, URIRef):
                item = _relation_payload(context, graph_name, source, predicate, target)
                item["direction"] = "in"
                output.append(item)
    output.sort(key=lambda item: (item["source_key"], item["verb"], item["target_key"], item["graph"], item["origin"], item["direction"]))
    return output


def _entity_payload(context: _Context, node_key: str) -> dict[str, Any]:
    record = context.records.get(node_key)
    if record is None:
        return _unresolved_payload(context, node_key)
    provenance = _provenance_for_node(context.connection, node_key)
    sections = _sections_for_full_id(context.connection, record.get("full_id"))
    source = next((item for item in provenance if item.get("full_id") == record.get("full_id")), None)
    if source is None and provenance:
        source = provenance[0]
    path = source.get("path") if source else (sections[0]["path"] if sections else None)
    title_path = source.get("title_path") if source else (sections[0]["title_path"] if sections else None)
    line_start = source.get("line_start") if source else (sections[0]["line_start"] if sections else None)
    line_end = source.get("line_end") if source else (sections[0]["line_end"] if sections else None)
    identity_status = PASS if record.get("full_id") and provenance else UNVERIFIED
    relations = _relations_for_node(context, node_key)
    return {
        "node_key": record["node_key"],

        "id": record.get("id"),
        "full_id": record.get("full_id"),
        "type": record.get("type"),
        "meta_class": record.get("meta_class"),
        "domain_class": record.get("domain_class"),
        "hierarchy": record.get("hierarchy"),
        "title": record.get("title"),
        "description": record.get("description"),
        "timestamp": record.get("timestamp"),
        "path": path,
        "title_path": title_path,
        "line_start": line_start,
        "line_end": line_end,
        "types": list(record.get("types") or []),
        "tags": list(record.get("tags") or []),
        "trust": {
            "status": identity_status,
            "identity": identity_status,
            "official_tier": "unverified",
            "missing_federation": False,
            **_trust_v2(
                identity_status,
                _relation_status_for_node(context, node_key),
                record.get("timestamp"),
                now=context.trust_now,
            ),
        },
        "sections": sections,
        "relations": relations,
        "behaviors": _behaviors_for_node(context, node_key),
        "axioms": _axioms_for_node(context, node_key),
        "provenance": provenance,
    }



def entity(config: Any, identity: Any) -> EntityResult:
    with _Context(config) as context:
        level, matches = _lookup(context, identity, _compatibility(config))
        query = {"identity": _clean_identity(identity), "matched_by": level}
        if len(matches) > 1:
            return EntityResult(
                AMBIGUOUS,
                query,
                [_entity_payload(context, node) for node in matches],
                context.coverage,
                [_error(AMBIGUOUS, f"身份匹配到 {len(matches)} 个候选: {_clean_identity(identity)}")],
            )
        if len(matches) == 1:
            item = _entity_payload(context, matches[0])
            return EntityResult(item["trust"]["status"], query, [item], context.coverage)
        if _term_exists(context, identity):
            item = _unresolved_payload(context, identity)
            unresolved_status = item["trust"]["status"]
            return EntityResult(
                unresolved_status,
                query,
                [item],
                context.coverage,
                [_error(unresolved_status, f"身份存在但缺少本地或联邦核实数据: {_clean_identity(identity)}")],
            )

        return EntityResult(
            NOT_FOUND,
            query,
            [],
            context.coverage,
            [_error(NOT_FOUND, f"未找到实体: {_clean_identity(identity)}")],
        )


def _whitelisted(path: str, config: Any) -> bool:
    normalized = str(path).replace("\\", "/")
    if not normalized or any(part.startswith(".") for part in Path(normalized).parts):
        return False
    basename = normalized.rsplit("/", 1)[-1]
    if basename in {"README.md", "AGENTS.md", "TODO-LIST.md"}:
        return False

    values = _normalized_config(config)
    repo_root = Path(values.get("repo_root") or values.get("repo") or Path.cwd()).expanduser()
    roots = []
    if values.get("doc_roots"):
        roots = [Path(item).expanduser() for item in values["doc_roots"]]
    elif _doc_root(config) is not None:
        roots = [_doc_root(config)]
    candidate = Path(normalized)
    if not candidate.is_absolute():
        candidate = repo_root / candidate
    for root in roots:
        if root is None:
            continue
        absolute_root = root if root.is_absolute() else repo_root / root
        try:
            relative = candidate.resolve().relative_to(absolute_root.resolve())
        except (OSError, RuntimeError, ValueError):
            continue
        parts = relative.parts
        if len(parts) == 1 and parts[0] in {"DESIGN.md", "INDEX-GUIDE.md"}:
            return True
        if parts and parts[0] == "knowledge" and relative.suffix == ".md":
            return True
    # Without a resolved DOC_DIR, retain the path-shape guard used by isolated fixtures.
    if not roots:
        if basename in {"DESIGN.md", "INDEX-GUIDE.md"}:
            return True
        return "/knowledge/" in "/" + normalized or normalized.startswith("knowledge/")
    return False


def _search_body(connection: sqlite3.Connection, row: Mapping[str, Any]) -> tuple[str, str]:
    stored = connection.execute(
        """
        SELECT body, source_id
          FROM document_sections
         WHERE path=? AND line_start=? AND line_end=?
         ORDER BY source_id
         LIMIT 1
        """,
        (row["path"], row["line_start"], row["line_end"]),
    ).fetchone()
    if stored is None:
        return row["snippet"], ""
    return stored["body"], stored["source_id"]


def search(config: Any, query: str, limit: int = 10, type_filter: Optional[str] = None, tag_filter: Optional[str] = None, full: bool = False) -> SearchResult:
    try:
        limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise UnsupportedRequestError("limit 必须为正整数") from exc
    if limit <= 0:
        raise UnsupportedRequestError("limit 必须为正整数")

    text = str(query or "").strip()
    if not text:
        with _Context(config) as context:
            return SearchResult(PASS, {"text": text, "limit": limit, "type": type_filter, "tag": tag_filter, "full": bool(full)}, [], context.coverage)
    with _Context(config) as context:
        try:
            # Oversample so whitelist/type/tag filters cannot starve a later valid hit.
            rows = search_sections(context.connection, text, limit=max(10000, limit * 100))
            schema_rows = search_schema_terms(context.connection, text, limit=max(10000, limit * 100))
        except FTSUnavailable:
            return SearchResult(
                UNVERIFIED,
                {"text": text, "limit": limit, "type": type_filter, "tag": tag_filter, "full": bool(full)},
                [],
                context.coverage,
                [_error(UNVERIFIED, "SQLite FTS5 trigram tokenizer unavailable")],
            )
        results = []
        for row in rows:
            if not _whitelisted(row["path"], config):
                continue
            record = context.by_full_id.get(row.get("full_id"))
            if type_filter and (not record or str(record.get("type") or "").casefold() != str(type_filter).casefold()):
                continue
            if tag_filter and (not record or str(tag_filter).casefold() not in {str(tag).casefold() for tag in record.get("tags") or ()}):
                continue
            body, source_id = _search_body(context.connection, row)
            if row.get("full_id"):
                trust_status = PASS if record else UNVERIFIED
            else:
                trust_status = "NOT_APPLICABLE"
            results.append({
                "path": row["path"],
                "title_path": row["title_path"],
                "line_start": int(row["line_start"]),
                "line_end": int(row["line_end"]),
                "full_id": row.get("full_id"),
                "node_key": record.get("node_key") if record else None,
                "id": record.get("id") if record else None,
                "type": record.get("type") if record else None,
                "tags": list(record.get("tags") or []) if record else [],
                "snippet": body if full else row["snippet"],
                "score": float(row["score"]),
                "trust": {
                    "status": trust_status,
                    "identity": trust_status,
                    "official_tier": "unverified",
                },
                "provenance": _provenance_for_source(context.connection, source_id) if source_id else [],
                "term_kind": "document",
                "ontology_scope": None,
                "schema_id": None,
            })
        for row in schema_rows:
            results.append({
                "path": None,
                "title_path": row["label"],
                "line_start": 0,
                "line_end": 0,
                "full_id": row["full_id"],
                "node_key": None,
                "id": None,
                "type": row["term_kind"],
                "tags": [],
                "snippet": row["snippet"],
                "score": float(row["score"]),
                "trust": {
                    "status": "NOT_APPLICABLE",
                    "identity": "NOT_APPLICABLE",
                    "official_tier": "unverified",
                },
                "provenance": [],
                "term_kind": row["term_kind"],
                "ontology_scope": row["ontology_scope"],
                "schema_id": row["schema_id"],
            })
        results.sort(key=lambda item: (
            item["score"],
            str(item.get("path") or ""),
            int(item.get("line_start") or 0),
            int(item.get("line_end") or 0),
            item.get("full_id") or "",
            item.get("term_kind") or "",
        ))
        kept = results[:limit]
        for item in kept:
            record = context.by_full_id.get(item.get("full_id"))
            item["trust"] = {
                **item["trust"],
                **_trust_v2(
                    item["trust"]["status"],
                    _relation_status_for_node(context, item.get("node_key")),
                    record.get("timestamp") if record else None,
                    now=context.trust_now,
                ),
            }
        return SearchResult(PASS, {"text": text, "limit": limit, "type": type_filter, "tag": tag_filter, "full": bool(full)}, kept, context.coverage)



def _validate_depth(depth: int, label: str = "depth") -> int:
    try:
        value = int(depth)
    except (TypeError, ValueError) as exc:
        raise UnsupportedRequestError(f"{label} 必须为 1 至 3") from exc
    if value < 1 or value > 3:
        raise UnsupportedRequestError(f"{label} 必须为 1 至 3")
    return value



def _edges(context: _Context) -> list[tuple[str, URIRef, URIRef, URIRef]]:
    output = []
    for graph_name in _QUERY_GRAPH_NAMES:
        graph = context.dataset.graph(GraphIRI.__members__[graph_name.upper()].value)
        for source, predicate, target in graph:
            if predicate in _METADATA_PREDICATES:
                continue
            if not isinstance(source, URIRef) or not isinstance(target, URIRef):
                continue
            output.append((graph_name, source, predicate, target))
    output.sort(key=lambda item: (item[0], str(item[1]), str(item[2]), str(item[3])))
    return output


def neighbors(config: Any, identity: Any, depth: int = 1, direction: str = "both") -> NeighborResult:
    depth = _validate_depth(depth)
    if direction not in {"in", "out", "both"}:
        raise UnsupportedRequestError("direction 必须为 in、out 或 both")

    with _Context(config) as context:
        level, matches = _lookup(context, identity, _compatibility(config))
        query = {"identity": _clean_identity(identity), "matched_by": level, "depth": depth, "direction": direction}
        if len(matches) > 1:
            return NeighborResult(AMBIGUOUS, query, [], context.coverage, [], [], depth, direction, [_error(AMBIGUOUS, "起点身份不唯一")])
        if not matches:
            if _term_exists(context, identity):
                item = _unresolved_payload(context, identity)
                unresolved_status = item["trust"]["status"]
                return NeighborResult(unresolved_status, query, [item], context.coverage, [item], [], depth, direction, [_error(unresolved_status, "起点缺少本地或联邦核实数据")])

            return NeighborResult(NOT_FOUND, query, [], context.coverage, [], [], depth, direction, [_error(NOT_FOUND, "未找到起点实体")])

        start = matches[0]
        adjacency = _edges(context)
        visited = {start}
        frontier = [start]
        node_depth = {start: 0}
        edge_results: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for current_depth in range(1, depth + 1):
            next_frontier = []
            for current in sorted(frontier):
                for graph_name, source, predicate, target in adjacency:
                    traversed = None
                    other = None
                    if direction in {"out", "both"} and str(source) == current:
                        traversed = "out"
                        other = str(target)
                    if direction in {"in", "both"} and str(target) == current:
                        traversed = "in"
                        other = str(source)
                    if traversed is None:
                        continue
                    key = (graph_name, str(source), str(predicate), str(target))
                    edge = edge_results.get(key)
                    if edge is None:
                        edge = _relation_payload(context, graph_name, source, predicate, target)
                        edge["key"] = "|".join(key)
                        edge["depth"] = current_depth
                        edge["direction"] = traversed
                        edge["traversal"] = traversed
                        edge_results[key] = edge
                    if other not in visited:
                        visited.add(other)
                        node_depth[other] = current_depth
                        next_frontier.append(other)
            frontier = sorted(set(next_frontier))
            if not frontier:
                break
        nodes = []
        unresolved = False
        for node_key in sorted(visited, key=lambda value: (node_depth.get(value, 0), value)):
            item = _entity_payload(context, node_key)
            item["depth"] = node_depth.get(node_key, depth)
            if item["trust"]["status"] != PASS:
                unresolved = True
            nodes.append(item)
        edges = sorted(edge_results.values(), key=lambda item: (item["depth"], item["source_key"], item["verb"], item["target_key"], item["graph"]))
        status = UNVERIFIED if unresolved else PASS
        errors = [_error(UNVERIFIED, "邻域包含未核实节点")] if unresolved else []
        return NeighborResult(status, query, nodes, context.coverage, nodes, edges, depth, direction, errors)


def path(config: Any, source: Any, target: Any, max_depth: int = 3) -> PathResult:
    max_depth = _validate_depth(max_depth, "max_depth")
    with _Context(config) as context:
        source_level, source_matches = _lookup(context, source, _compatibility(config))
        target_level, target_matches = _lookup(context, target, _compatibility(config))
        query = {
            "source": _clean_identity(source),
            "target": _clean_identity(target),
            "source_matched_by": source_level,
            "target_matched_by": target_level,
            "max_depth": max_depth,
        }
        if len(source_matches) > 1 or len(target_matches) > 1:
            return PathResult(AMBIGUOUS, query, [], context.coverage, False, [], [], [], max_depth, [_error(AMBIGUOUS, "路径端点身份不唯一")])
        if not source_matches or not target_matches:
            unresolved = (not source_matches and _term_exists(context, source)) or (not target_matches and _term_exists(context, target))
            status = _unresolved_host_status(context.config) if unresolved else NOT_FOUND

            return PathResult(status, query, [], context.coverage, False, [], [], [], max_depth, [_error(status, "路径端点不可定位")])

        start = source_matches[0]
        goal = target_matches[0]
        queue = deque([(start, 0)])
        visited = {start}
        predecessor: dict[str, tuple[str, tuple[str, URIRef, URIRef, URIRef]]] = {}
        adjacency = [item for item in _edges(context) if item[0] in {"asserted", "federation"}]
        found = start == goal
        while queue and not found:
            current, current_depth = queue.popleft()
            if current_depth >= max_depth:
                continue
            for edge in adjacency:
                graph_name, edge_source, predicate, edge_target = edge
                if str(edge_source) != current:
                    continue
                other = str(edge_target)
                if other in visited:
                    continue
                visited.add(other)
                predecessor[other] = (current, edge)
                if other == goal:
                    found = True
                    break
                queue.append((other, current_depth + 1))

        if not found:
            return PathResult(NOT_FOUND, query, [], context.coverage, False, [], [], [], max_depth, [_error(NOT_FOUND, "未找到正向显式路径")])

        chain = [goal]
        traversed_edges = []
        cursor = goal
        while cursor != start:
            previous, edge = predecessor[cursor]
            traversed_edges.append(edge)
            chain.append(previous)
            cursor = previous
        chain.reverse()
        traversed_edges.reverse()
        nodes = [_entity_payload(context, node) for node in chain]
        edges = []
        for index, edge in enumerate(traversed_edges, start=1):
            graph_name, edge_source, predicate, edge_target = edge
            item = _relation_payload(context, graph_name, edge_source, predicate, edge_target)
            item["depth"] = index
            item["direction"] = "out"
            item["traversal"] = "out"
            item["forward"] = True
            item["key"] = "|".join((graph_name, str(edge_source), str(predicate), str(edge_target)))
            edges.append(item)
        unresolved = any(node["trust"]["status"] != PASS for node in nodes)
        status = UNVERIFIED if unresolved else PASS
        errors = [_error(UNVERIFIED, "路径包含未核实节点")] if unresolved else []
        identities = [node["full_id"] or node["node_key"] for node in nodes]
        return PathResult(status, query, nodes, context.coverage, True, identities, nodes, edges, max_depth, errors)


def stats(config: Any) -> StatsResult:
    connection = _connect(config)
    try:
        documents = int(connection.execute("SELECT COUNT(DISTINCT path) FROM document_sections").fetchone()[0])
        sections = int(connection.execute("SELECT COUNT(*) FROM document_sections").fetchone()[0])
        entities = int(
            connection.execute(
                """
                SELECT COUNT(DISTINCT q.subject_id)
                  FROM quads q
                  JOIN graphs g ON g.id=q.graph_id
                  JOIN terms p ON p.id=q.predicate_id
                 WHERE g.name='asserted' AND p.value=?
                """,
                (str(AK.fullId),),
            ).fetchone()[0]
        )
        counts = {name: 0 for name in _GRAPH_NAMES}
        for row in connection.execute(
            "SELECT g.name, COUNT(*) FROM graphs g LEFT JOIN quads q ON q.graph_id=g.id GROUP BY g.id ORDER BY g.id"
        ):
            counts[row[0]] = int(row[1])
        coverage = _coverage(connection, config)
        item = {
            "documents": documents,
            "sections": sections,
            "entities": entities,
            "edges": counts,
        }
        return StatsResult(PASS, {}, [item], coverage, documents, sections, entities, counts)
    finally:
        connection.close()

def status_exit_code(status: str) -> int:
    from .formatting import exit_code_for_status
    return exit_code_for_status(status)


__all__ = [
    "AMBIGUOUS",
    "EntityResult",
    "NOT_FOUND",
    "NeighborResult",
    "PASS",
    "PathResult",
    "QueryResult",
    "SearchResult",
    "StatsResult",
    "UNSUPPORTED",
    "UNVERIFIED",
    "database_path",
    "entity",
    "load_dataset",
    "neighbors",
    "path",
    "search",
    "stats",
    "status_exit_code",
]
