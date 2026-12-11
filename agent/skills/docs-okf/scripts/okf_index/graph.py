"""Derived entity graph, federation records and cycle-safe traversal.

The Markdown files stay authoritative. This module turns only nine-field
entities into graph nodes, keeps every explicit relation declaration (including
unresolved targets), and records registered federation links. Queries read the
derived SQLite index and never infer an unregistered library location.
"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

from okf_index.config import IndexConfig
from okf_index.scan import NINE_FIELDS, Document, parse_frontmatter

IDENTITY_UNVERIFIED = "UNVERIFIED"
RELATION_ORIGIN = "explicit"

_PARENT = {
    "application": "system",
    "system": "solution",
    "solution": "company",
}
_CHILD = {value: key for key, value in _PARENT.items()}


@dataclass(frozen=True)
class EntityRow:
    node_key: str
    id: str
    full_id: Optional[str]
    path: str
    layer: str
    type: str
    perspective: str
    hierarchy: str
    layer_scope: str
    identity_status: str
    timestamp: Optional[str] = None


@dataclass(frozen=True)
class RelationRow:
    source_key: str
    verb: str
    target_key: str
    target_id: str
    section: str
    status: str
    origin: str


@dataclass(frozen=True)
class FederationRow:
    source_root: str
    entry_type: str
    target_layer: str
    target_id: str
    repository: str
    path: str
    dir: str
    status: str


@dataclass
class GraphBuild:
    entities: list[EntityRow]
    relations: list[RelationRow]
    federation: list[FederationRow]
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GraphNode:
    node_key: str
    id: str
    full_id: Optional[str]
    path: str
    layer: str
    type: str
    perspective: str
    hierarchy: str
    layer_scope: str
    identity_status: str
    available: bool = True


@dataclass(frozen=True)
class GraphEdge:
    source_key: str
    verb: str
    target_key: str
    target_id: str
    section: str
    status: str
    origin: str
    source_available: bool = True
    target_available: bool = True


@dataclass
class GraphResult:
    identity: str
    depth: int
    direction: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    warnings: list[str] = field(default_factory=list)
    status: str = "PASS"

    @property
    def entities(self) -> list[GraphNode]:
        return self.nodes

    @property
    def relations(self) -> list[GraphEdge]:
        return self.edges


@dataclass
class PathResult:
    source: str
    target: str
    max_depth: int
    found: bool
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    warnings: list[str] = field(default_factory=list)
    status: str = "NOT_FOUND"

    @property
    def path(self) -> list[str]:
        return [node.node_key for node in self.nodes]

    @property
    def identities(self) -> list[str]:
        return [node.full_id or node.id for node in self.nodes]


def _prepend_import_path(path: Path) -> None:
    value = str(path.resolve())
    if value not in sys.path:
        sys.path.insert(0, value)


def _shared(config: IndexConfig) -> dict[str, Any]:
    """Import shared federation/path helpers from the configured Agent tree."""
    _prepend_import_path(config.agent_tree / "skills/docs-okf/scripts")
    _prepend_import_path(config.agent_tree / "scripts/tools")

    from knowledge_validation import federation  # noqa: PLC0415
    from knowledge_validation import relations  # noqa: PLC0415
    from knowledge_validation.context import Snapshot  # noqa: PLC0415
    from knowledge_validation.core import entity_candidate  # noqa: PLC0415
    import okf_cross_layer  # noqa: PLC0415
    from validate_link_reachable import prose_only  # noqa: PLC0415

    return {
        "World": federation.World,
        "Snapshot": Snapshot,
        "entity_candidate": entity_candidate,
        "parse_entries": federation.parse_entries,
        "parse_relations": relations.parse,
        "prose_only": prose_only,
        "okf_cross_layer": okf_cross_layer,
    }


def _without_child_entries(text: str, entries: list[dict[str, Any]]) -> str:
    """Remove type:child blocks before default World traversal.

    The shared ``World`` marks its starting bundle as a consumer, which means it
    would otherwise expand every registered child. Default graph loading must
    stay at current + parent/dependency scope, so child registrations are
    filtered from the in-memory snapshot only; the source YAML is unchanged.
    Parsed federation entries decide which blocks are children, so field order
    and quoted scalar values follow the shared parser rather than line text.
    """
    lines = text.splitlines(keepends=True)
    prefix: list[str] = []
    blocks: list[list[str]] = []
    current: Optional[list[str]] = None
    for line in lines:
        if re.match(r"^\s*-\s+[a-z_]+:\s*", line):
            if current is not None:
                blocks.append(current)
            current = [line]
        elif current is None:
            prefix.append(line)
        else:
            current.append(line)
    if current is not None:
        blocks.append(current)

    if len(blocks) != len(entries):
        return text

    kept: list[str] = []
    for entry, block in zip(entries, blocks):
        if entry.get("type") == "child":
            continue
        kept.extend(block)
    return "".join(prefix + kept)


def _bash5_candidate() -> Optional[str]:
    candidates = [
        os.environ.get("BASH"),
        shutil.which("bash"),
        "/opt/homebrew/bin/bash",
        "/usr/local/bin/bash",
        "/opt/local/bin/bash",
    ]
    seen: set[str] = set()
    for value in candidates:
        if not value:
            continue
        path = Path(value).expanduser()
        key = str(path)
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        try:
            result = subprocess.run(
                [key, "-c", 'printf "%s" "${BASH_VERSINFO[0]}"'],
                capture_output=True,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and result.stdout.strip().isdigit() and int(result.stdout.strip()) >= 5:
            return key
    return None


def load_world(config: IndexConfig):
    """Load the current layer plus readable registered parents/dependencies.

    Children and consumers are intentionally not expanded here. A later caller
    may pass explicit consumers to the shared ``World`` adapter when required.
    """
    shared = _shared(config)
    World = shared["World"]
    Snapshot = shared["Snapshot"]
    current_links = (config.doc_root / "knowledge-links.yaml").resolve()

    class DefaultScopeSnapshot(Snapshot):
        def __init__(self) -> None:
            super().__init__()
            self.original_entries = None

        def observe_optional(self, path: Path):
            text = super().observe_optional(path)
            if text is None or Path(path).resolve() != current_links:
                return text
            try:
                self.original_entries = shared["parse_entries"](text)
            except ValueError:
                return text
            return _without_child_entries(text, self.original_entries)

    snapshot = DefaultScopeSnapshot()
    added_bash = None
    if not os.environ.get("KNOWLEDGE_VALIDATION_BASH"):
        candidate = _bash5_candidate()
        if candidate is not None:
            added_bash = candidate
            os.environ["KNOWLEDGE_VALIDATION_BASH"] = candidate
    try:
        world = World(config.doc_root, config.layer, snapshot=snapshot)
    finally:
        if added_bash is not None:
            os.environ.pop("KNOWLEDGE_VALIDATION_BASH", None)
    if snapshot.original_entries is not None:
        world.entries[config.doc_root.resolve()] = snapshot.original_entries
    return world


def _record_relative_path(record: dict[str, Any]) -> str:
    root = Path(record["root"]).resolve()
    path = Path(record["path"]).resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def _node_key(config: IndexConfig, record: dict[str, Any]) -> str:
    relative = _record_relative_path(record)
    root = Path(record["root"]).resolve()
    layer = str(record.get("layer") or config.layer)
    if root == config.doc_root.resolve():
        return f"{layer}:{relative}"
    return f"external:{layer}:{relative}"


def _meta(record: dict[str, Any]) -> dict[str, Any]:
    value = record.get("meta")
    return value if isinstance(value, dict) else {}


def _nine_field_record(record: dict[str, Any]) -> bool:
    meta = _meta(record)
    return all(field_name in meta for field_name in NINE_FIELDS)


def _record_id(record: dict[str, Any]) -> str:
    value = record.get("id") or _meta(record).get("id")
    if value:
        return str(value)
    return Path(record["path"]).stem


def _entity_row(config: IndexConfig, record: dict[str, Any]) -> EntityRow:
    meta = _meta(record)
    timestamp = meta.get("timestamp")
    return EntityRow(
        node_key=_node_key(config, record),
        id=_record_id(record),
        full_id=record.get("full_id"),
        path=_record_relative_path(record),
        layer=str(record.get("layer") or config.layer),
        type=str(meta.get("type") or record.get("type") or ""),
        perspective=str(meta.get("perspective") or ""),
        hierarchy=str(meta.get("hierarchy") or ""),
        layer_scope=str(meta.get("layer_scope") or ""),
        identity_status=str(record.get("identity_status") or IDENTITY_UNVERIFIED),
        timestamp=str(timestamp) if timestamp not in (None, "") else None,
    )


def _pseudo_record(doc: Document, meta: dict[str, Any], root: Path) -> dict[str, Any]:
    ontology = meta.get("ontology") if isinstance(meta.get("ontology"), dict) else {}
    full_id = meta.get("full_id") or ontology.get("full_id")
    hierarchy = str(meta.get("hierarchy") or "")
    identity_status = IDENTITY_UNVERIFIED if hierarchy in {"MS", "API"} else "PASS"
    return {
        "id": meta.get("id") or Path(doc.path).stem,
        "full_id": str(full_id) if full_id else None,
        "meta": meta,
        "path": root / doc.path,
        "root": root,
        "layer": doc.layer,
        "body": doc.body,
        "edges": [],
        "valid": True,
        "selected": True,
        "identity_status": identity_status,
    }


def _record_index(world: Any) -> dict[tuple[Path, Path], dict[str, Any]]:
    result: dict[tuple[Path, Path], dict[str, Any]] = {}
    for record in getattr(world, "records", []):
        root = Path(record["root"]).resolve()
        path = Path(record["path"]).resolve()
        result[(root, path)] = record
    return result


def _external_node(source_layer: str, target_id: str) -> EntityRow:
    hierarchy = target_id.split("-", 1)[0] if "-" in target_id else ""
    return EntityRow(
        node_key=f"external:{source_layer}:{target_id}",
        id=target_id,
        full_id=None,
        path="",
        layer=source_layer,
        type="",
        perspective="",
        hierarchy=hierarchy,
        layer_scope="",
        identity_status=IDENTITY_UNVERIFIED,
    )


def _matching_candidate(world: Any, source: dict[str, Any], target_id: str) -> Optional[dict[str, Any]]:
    """Resolve a unique physical target in the already-read scope.

    ``World.target`` enforces full identity verification. Graph extraction must
    not drop a real node merely because its identity is UNVERIFIED, so this
    fallback accepts one unique, in-scope physical candidate without guessing.
    """
    try:
        scope, error = world.scope(source, target_id)
    except (AttributeError, KeyError, ValueError):
        scope, error = {Path(source["root"]).resolve()}, None
    if error:
        return None
    candidates = []
    for record in getattr(world, "records", []):
        if Path(record["root"]).resolve() not in scope:
            continue
        identity = record.get("full_id") if "/" in target_id else record.get("id")
        if identity == target_id:
            candidates.append(record)
    return candidates[0] if len(candidates) == 1 else None


def _target(
    world: Any,
    source: dict[str, Any],
    target_id: str,
) -> tuple[Optional[dict[str, Any]], str, str]:
    try:
        destination, status, evidence = world.target(source, target_id)
    except (AttributeError, KeyError, ValueError) as exc:
        destination, status, evidence = None, IDENTITY_UNVERIFIED, str(exc)
    if destination is not None:
        return destination, status, evidence
    candidate = _matching_candidate(world, source, target_id)
    if candidate is not None and _nine_field_record(candidate):
        return candidate, status, evidence
    return None, status, evidence


def _relations_for_record(
    record: dict[str, Any],
    document: Optional[Document],
    parse_relations: Any,
    prose_only: Any,
) -> list[tuple[str, str, str]]:
    if document is not None:
        document_edges, _declarations = parse_relations(
            document.body, prose_only
        )
        return list(document_edges)
    text = str(record.get("body") or "")
    if text:
        edges, _declarations = parse_relations(text, prose_only)
        return list(edges)
    return list(record.get("edges") or [])


def _federation_status(
    world: Any,
    target: Optional[Path],
    entry_type: str,
    target_id: str,
) -> str:
    if target is None:
        return IDENTITY_UNVERIFIED
    coverage = {
        Path(item["root"]).resolve(): item.get("status", IDENTITY_UNVERIFIED)
        for item in getattr(world, "coverage", [])
    }
    target = target.resolve()
    if target in getattr(world, "readable", set()):
        if entry_type != "dependency" or not target_id:
            return "PASS"
        catalog = getattr(world, "catalog", None)
        if catalog is None:
            return IDENTITY_UNVERIFIED
        destination, status, _evidence = catalog.resolve(target_id)
        if destination is None:
            return status
        if Path(destination["root"]).resolve() != target:
            return IDENTITY_UNVERIFIED
        return status
    return str(coverage.get(target, IDENTITY_UNVERIFIED))


def _contained(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _federation_rows(config: IndexConfig, world: Any, cross_layer: Any) -> list[FederationRow]:
    rows: list[FederationRow] = []
    for source_root, entries in getattr(world, "entries", {}).items():
        source_root = Path(source_root).resolve()
        source_layer = str(
            getattr(world, "layers", {}).get(source_root)
            or (config.layer if source_root == config.doc_root.resolve() else "")
        )
        for entry in entries:
            entry_type = str(entry.get("type") or "")
            target_ids = [""]
            if entry_type == "dependency":
                target_ids = list(entry.get("entity_ids") or [""])
            target: Optional[Path] = None
            if entry_type == "parent":
                target = getattr(world, "parents", {}).get(source_root)
                target_layer = _PARENT.get(source_layer, "")
            elif entry_type == "child":
                target_layer = _CHILD.get(source_layer, "")
            elif entry_type == "dependency":
                target_layer = str(entry.get("target_layer") or "")
            else:
                target_layer = str(entry.get("dir") or "")

            try:
                base = cross_layer.resolve_link_path(source_root, entry.get("path", ""))
                dir_value = str(entry.get("dir") or "")
                candidate = (base / dir_value).resolve()
                if Path(dir_value).is_absolute() or not _contained(candidate, base.resolve()):
                    candidate = None
                if target is None and candidate is not None:
                    target = candidate
            except (OSError, ValueError, RuntimeError):
                target = None

            for target_id in target_ids:
                if entry_type == "dependency":
                    target = getattr(world, "dependencies", {}).get((source_root, target_id), target)
                rows.append(
                    FederationRow(
                        source_root=str(source_root),
                        entry_type=entry_type,
                        target_layer=str(target_layer or ""),
                        target_id=str(target_id),
                        repository=str(entry.get("repository") or ""),
                        path=str(entry.get("path") or ""),
                        dir=str(entry.get("dir") or ""),
                        status=_federation_status(world, target, entry_type, target_id),
                    )
                )
    rows.sort(key=lambda row: (row.source_root, row.entry_type, row.target_id, row.path))
    return rows


def build_graph(config: IndexConfig, documents: list[Document], world: Any) -> GraphBuild:
    """Build canonical forward entity/federation rows without mutating sources."""
    shared = _shared(config)
    entity_candidate = shared["entity_candidate"]
    parse_relations = shared["parse_relations"]
    prose_only = shared["prose_only"]
    record_by_path = _record_index(world)
    local_root = config.doc_root.resolve()
    local_knowledge_root = config.knowledge_root.resolve()

    warnings: list[str] = []
    for issue in getattr(world, "issues", []):
        warnings.append(
            "federation %s: %s: %s"
            % (issue.get("status", IDENTITY_UNVERIFIED), issue.get("root", ""), issue.get("evidence", ""))
        )

    sources: list[tuple[dict[str, Any], Optional[Document]]] = []
    local_seen: set[Path] = set()
    for doc in documents:
        if not doc.is_entity:
            continue
        meta, _body, warning = parse_frontmatter(doc.raw)
        if warning:
            warnings.append("%s: %s" % (doc.path, warning))
        if not all(field_name in meta for field_name in NINE_FIELDS):
            continue
        absolute = (local_knowledge_root / doc.path).resolve()
        if not entity_candidate(absolute, local_root, meta):
            continue
        record = record_by_path.get((local_root, absolute))
        if record is None:
            record = _pseudo_record(doc, meta, local_root)
        local_seen.add(absolute)
        sources.append((record, doc))

    for record in getattr(world, "records", []):
        root = Path(record["root"]).resolve()
        absolute = Path(record["path"]).resolve()
        if root == local_root and absolute in local_seen:
            continue
        if not _nine_field_record(record):
            continue
        sources.append((record, None))

    entities: dict[str, EntityRow] = {}
    for record, _document in sources:
        row = _entity_row(config, record)
        entities[row.node_key] = row

    relations: dict[tuple[str, str, str, str], RelationRow] = {}
    for record, document in sources:
        source_row = _entity_row(config, record)
        for verb, raw_target, section in _relations_for_record(
            record, document, parse_relations, prose_only
        ):
            target_record, status, _evidence = _target(world, record, raw_target)
            if target_record is None:
                target_key = f"external:{source_row.layer}:{raw_target}"
                target_id = raw_target
                entities.setdefault(target_key, _external_node(source_row.layer, raw_target))
            else:
                target_key = _node_key(config, target_record)
                target_id = str(target_record.get("full_id") or _record_id(target_record))
                entities.setdefault(target_key, _entity_row(config, target_record))
            key = (source_row.node_key, verb, target_key, section)
            relations.setdefault(
                key,
                RelationRow(
                    source_key=source_row.node_key,
                    verb=verb,
                    target_key=target_key,
                    target_id=target_id,
                    section=section,
                    status=status,
                    origin=RELATION_ORIGIN,
                ),
            )

    federation = _federation_rows(config, world, shared["okf_cross_layer"])
    entity_rows = sorted(entities.values(), key=lambda row: row.node_key)
    relation_rows = sorted(
        relations.values(),
        key=lambda row: (row.source_key, row.verb, row.target_key, row.section),
    )
    return GraphBuild(
        entities=entity_rows,
        relations=relation_rows,
        federation=federation,
        warnings=warnings,
    )


def _validate_depth(depth: int) -> None:
    if depth < 1 or depth > 3:
        raise ValueError("depth 必须为 1 至 3")


def _validate_direction(direction: str) -> None:
    if direction not in ("in", "out", "both"):
        raise ValueError("direction 必须为 in、out 或 both")


def _row_to_node(row: sqlite3.Row) -> GraphNode:
    path = row["path"] or ""
    return GraphNode(
        node_key=row["node_key"],
        id=row["id"] or "",
        full_id=row["full_id"],
        path=path,
        layer=row["layer"] or "",
        type=row["type"] or "",
        perspective=row["perspective"] or "",
        hierarchy=row["hierarchy"] or "",
        layer_scope=row["layer_scope"] or "",
        identity_status=row["identity_status"] or IDENTITY_UNVERIFIED,
        available=bool(path),
    )


def _row_to_relation(row: sqlite3.Row) -> RelationRow:
    return RelationRow(
        source_key=row["source_key"],
        verb=row["verb"],
        target_key=row["target_key"],
        target_id=row["target_id"] or "",
        section=row["section"] or "",
        status=row["status"] or IDENTITY_UNVERIFIED,
        origin=row["origin"] or "",
    )


def _resolve_identity(con: sqlite3.Connection, identity: str) -> tuple[list[sqlite3.Row], str]:
    for column in ("node_key", "full_id", "id"):
        rows = con.execute(f"SELECT * FROM entities WHERE {column}=?", (identity,)).fetchall()
        if rows:
            unique = {row["node_key"]: row for row in rows}
            return list(unique.values()), ""
    return [], "图中未找到身份: %s" % identity


def _edge(row: RelationRow, nodes: dict[str, GraphNode]) -> GraphEdge:
    return GraphEdge(
        source_key=row.source_key,
        verb=row.verb,
        target_key=row.target_key,
        target_id=row.target_id,
        section=row.section,
        status=row.status,
        origin=row.origin,
        source_available=nodes.get(row.source_key, GraphNode(
            row.source_key, row.source_key, None, "", "", "", "", "", "", IDENTITY_UNVERIFIED, False
        )).available,
        target_available=nodes.get(row.target_key, GraphNode(
            row.target_key, row.target_id, None, "", "", "", "", "", "", IDENTITY_UNVERIFIED, False
        )).available,
    )


def _query_nodes(con: sqlite3.Connection, keys: Iterable[str]) -> dict[str, GraphNode]:
    values = sorted(set(keys))
    if not values:
        return {}
    placeholders = ",".join("?" for _ in values)
    rows = con.execute(
        "SELECT * FROM entities WHERE node_key IN (%s)" % placeholders,
        tuple(values),
    ).fetchall()
    return {row["node_key"]: _row_to_node(row) for row in rows}


def neighbors(
    config: IndexConfig,
    identity: str,
    depth: int = 1,
    direction: str = "both",
) -> GraphResult:
    """Return a cycle-safe local neighborhood from canonical forward edges."""
    _validate_depth(depth)
    _validate_direction(direction)
    if not config.index_db.is_file():
        raise FileNotFoundError("索引不存在: %s" % config.index_db)

    con = sqlite3.connect(str(config.index_db))
    con.row_factory = sqlite3.Row
    try:
        matches, warning = _resolve_identity(con, identity)
        if len(matches) != 1:
            if len(matches) > 1:
                warning = "身份不唯一，禁止猜测: %s" % identity
            return GraphResult(identity, depth, direction, [], [], [warning], "UNVERIFIED" if matches else "NOT_FOUND")

        start = matches[0]["node_key"]
        visited_nodes = {start}
        seen_edges: set[tuple[str, str, str, str, str, str, str]] = set()
        edges: list[RelationRow] = []
        frontier = {start}

        for _level in range(depth):
            if not frontier:
                break
            values = sorted(frontier)
            placeholders = ",".join("?" for _ in values)
            if direction == "out":
                where = "source_key IN (%s)" % placeholders
                params = tuple(values)
            elif direction == "in":
                where = "target_key IN (%s)" % placeholders
                params = tuple(values)
            else:
                where = "(source_key IN (%s) OR target_key IN (%s))" % (placeholders, placeholders)
                params = tuple(values + values)
            rows = con.execute("SELECT * FROM relations WHERE %s" % where, params).fetchall()
            next_frontier: set[str] = set()
            for row in rows:
                edge_key = (
                    row["source_key"], row["verb"], row["target_key"],
                    row["target_id"] or "", row["section"] or "",
                    row["status"] or "", row["origin"] or "",
                )
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append(_row_to_relation(row))
                if direction in ("out", "both") and row["source_key"] in frontier:
                    next_frontier.add(row["target_key"])
                if direction in ("in", "both") and row["target_key"] in frontier:
                    next_frontier.add(row["source_key"])
            next_frontier -= visited_nodes
            visited_nodes.update(next_frontier)
            frontier = next_frontier

        nodes = _query_nodes(con, visited_nodes)
        ordered_nodes = [nodes[key] for key in sorted(nodes)]
        ordered_edges = [_edge(row, nodes) for row in sorted(
            edges,
            key=lambda item: (item.source_key, item.verb, item.target_key, item.section),
        )]
        status = "PASS"
        if any(not node.available for node in ordered_nodes) or any(edge.status != "PASS" for edge in ordered_edges):
            status = "UNVERIFIED"
        return GraphResult(identity, depth, direction, ordered_nodes, ordered_edges, [], status)
    finally:
        con.close()


def find_path(
    config: IndexConfig,
    source: str,
    target: str,
    max_depth: int = 3,
) -> PathResult:
    """Find a directed forward path, deduplicating identities and edges."""
    _validate_depth(max_depth)
    if not config.index_db.is_file():
        raise FileNotFoundError("索引不存在: %s" % config.index_db)

    con = sqlite3.connect(str(config.index_db))
    con.row_factory = sqlite3.Row
    try:
        source_rows, source_warning = _resolve_identity(con, source)
        target_rows, target_warning = _resolve_identity(con, target)
        warnings = [item for item in (source_warning, target_warning) if item]
        if len(source_rows) != 1 or len(target_rows) != 1:
            if len(source_rows) > 1 or len(target_rows) > 1:
                warnings.append("身份不唯一，禁止猜测")
            return PathResult(source, target, max_depth, False, [], [], warnings, "UNVERIFIED" if warnings else "NOT_FOUND")

        source_key = source_rows[0]["node_key"]
        target_key = target_rows[0]["node_key"]
        if source_key == target_key:
            nodes = _query_nodes(con, [source_key])
            return PathResult(source, target, max_depth, True, [nodes[source_key]], [], [], "PASS")

        queue: list[tuple[str, list[str], list[RelationRow], int]] = [(source_key, [source_key], [], 0)]
        visited = {source_key}
        found: Optional[tuple[list[str], list[RelationRow]]] = None
        while queue:
            current, node_path, edge_path, level = queue.pop(0)
            if level >= max_depth:
                continue
            rows = con.execute("SELECT * FROM relations WHERE source_key=?", (current,)).fetchall()
            for row in rows:
                relation = _row_to_relation(row)
                next_key = relation.target_key
                if next_key == target_key:
                    found = (node_path + [next_key], edge_path + [relation])
                    queue.clear()
                    break
                if next_key not in visited:
                    visited.add(next_key)
                    queue.append((next_key, node_path + [next_key], edge_path + [relation], level + 1))
        if found is None:
            return PathResult(source, target, max_depth, False, [], [], [], "NOT_FOUND")

        node_keys, relation_rows = found
        nodes = _query_nodes(con, node_keys)
        ordered_nodes = [nodes[key] for key in node_keys if key in nodes]
        edge_rows = [_edge(row, nodes) for row in relation_rows]
        return PathResult(source, target, max_depth, True, ordered_nodes, edge_rows, [], "PASS")
    finally:
        con.close()


__all__ = [
    "EntityRow",
    "FederationRow",
    "GraphBuild",
    "GraphEdge",
    "GraphNode",
    "GraphResult",
    "PathResult",
    "RelationRow",
    "build_graph",
    "find_path",
    "load_world",
    "neighbors",
]
