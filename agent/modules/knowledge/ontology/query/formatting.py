"""Stable JSON and text presentation for the unified ontology CLI.

The six top-level keys are the public envelope.  Result list construction in
``ontology.query`` owns child ordering; this module only normalizes values and
preserves insertion order when serializing.
"""
from __future__ import annotations

import dataclasses
import json
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from modules.knowledge.ontology.model.status import QueryStatus, ValidationStatus, exit_code, query_exit_code

TOP_LEVEL_KEYS = ("status", "command", "query", "results", "coverage", "errors")


def jsonable(value: Any) -> Any:
    """Convert common Python values without changing mapping order."""
    if dataclasses.is_dataclass(value):
        value = dataclasses.asdict(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def envelope(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return the stable six-key envelope in contract order."""
    data = jsonable(payload)
    return {key: data.get(key) for key in TOP_LEVEL_KEYS}


def make_envelope(
    *,
    status: Any,
    command: str,
    query: Any = None,
    results: Any = None,
    coverage: Any = None,
    errors: Any = None,
) -> dict[str, Any]:
    """Build a fully materialized six-key envelope for CLI/runtime failures."""
    return envelope({
        "status": status,
        "command": command,
        "query": {} if query is None else query,
        "results": [] if results is None else results,
        "coverage": {} if coverage is None else coverage,
        "errors": [] if errors is None else errors,
    })


def _status_value(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


def _inferred_command(result: Any) -> str:
    name = result.__class__.__name__
    if name == "BuildResult":
        return "build"
    if name == "ValidationReport":
        return "validate"
    return name.replace("Result", "").lower() or "unknown"


def _fallback_errors(status: Any, messages: Any) -> list[dict[str, Any]]:
    if str(status) in {"PASS", "NOT_APPLICABLE", "LAYER_CROSS"}:
        return []
    values = [str(item) for item in messages or ()]
    return [{"code": str(status), "message": value} for value in values]


def result_payload(result: Any) -> dict[str, Any]:
    if hasattr(result, "to_payload"):
        return envelope(result.to_payload())
    if isinstance(result, Mapping):
        return envelope(result)
    if dataclasses.is_dataclass(result):
        status = _status_value(getattr(result, "status", "UNVERIFIED"))
        command = str(getattr(result, "command", _inferred_command(result)))
        query = getattr(result, "query", {}) or {}
        coverage = getattr(result, "coverage", None)
        messages = getattr(result, "messages", ())
        report = getattr(result, "report", None)
        if not messages and report is not None:
            messages = getattr(report, "messages", ())
        results = getattr(result, "results", None)
        if results is None:
            item: dict[str, Any] = {"status": status}
            if command == "build":
                for key in ("db_path", "build_id", "schema_hash", "source_hash", "quad_count"):
                    value = getattr(result, key, None)
                    if value is not None:
                        item[key] = value
            if messages:
                item["messages"] = [str(message) for message in messages]
            results = [item]
        if coverage is None:
            db_path = getattr(result, "db_path", None)
            coverage = {
                "database": str(db_path) if db_path is not None else None,
                "graphs": ["ontology", "asserted", "inferred", "federation"],
            }
        errors = getattr(result, "errors", None)
        if errors is None:
            errors = _fallback_errors(status, messages)
        return envelope({
            "status": status,
            "command": command,
            "query": query,
            "results": results,
            "coverage": coverage,
            "errors": errors,
        })
    raise TypeError("emit_json 需要 Result、dataclass 或映射")


def emit_json(result: Any) -> str:
    """Serialize one stable JSON object plus a trailing newline."""
    return json.dumps(
        result_payload(result),
        ensure_ascii=False,
        separators=(",", ":"),
    ) + "\n"


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).replace("\t", " ").replace("\n", " ")


def _node_text(node: Mapping[str, Any]) -> str:
    identity = node.get("id") or node.get("node_key") or node.get("id") or ""
    trust = node.get("trust") if isinstance(node.get("trust"), Mapping) else {}
    status = trust.get("status") or node.get("status") or ""
    line_range = ""
    if node.get("line_start") is not None:
        line_range = f"{node.get('line_start')}-{node.get('line_end', node.get('line_start'))}"
    return "\t".join(
        _cell(value)
        for value in (
            "node",
            identity,
            node.get("path") or "",
            status,
            node.get("title_path") or "",
            line_range,
        )
    )


def _edge_text(edge: Mapping[str, Any], identities: Mapping[str, str] | None = None) -> str:
    provenance = edge.get("provenance") if isinstance(edge.get("provenance"), list) else []
    identities = identities or {}
    source_key = str(edge.get("source_key") or "")
    target_key = str(edge.get("target_key") or "")
    return "\t".join(
        _cell(value)
        for value in (
            "edge",
            edge.get("direction") or edge.get("traversal") or "",
            identities.get(source_key, source_key),
            edge.get("verb") or edge.get("predicate") or "",
            identities.get(target_key, target_key),
            edge.get("graph") or "",
            edge.get("origin") or "",
            f"provenance={len(provenance)}",
        )
    )


def _provenance_text(edge: Mapping[str, Any], identities: Mapping[str, str]) -> list[str]:
    provenance = edge.get("provenance") if isinstance(edge.get("provenance"), list) else []
    source_key = str(edge.get("source_key") or "")
    target_key = str(edge.get("target_key") or "")
    direction = edge.get("direction") or edge.get("traversal") or ""
    verb = edge.get("verb") or edge.get("predicate") or ""
    lines = []
    for entry in provenance:
        if not isinstance(entry, Mapping):
            continue
        path = entry.get("path") or ""
        line_start = entry.get("line_start")
        line_end = entry.get("line_end", line_start)
        location = f"{path}:{line_start}-{line_end}" if path and line_start is not None else path
        graphs = entry.get("graphs")
        origins = entry.get("origins")
        graph_value = ",".join(str(value) for value in graphs) if isinstance(graphs, list) and graphs else (edge.get("graph") or "")
        origin_value = ",".join(str(value) for value in origins) if isinstance(origins, list) and origins else (edge.get("origin") or "")
        lines.append(
            "\t".join((
                "provenance",
                _cell(direction),
                _cell(identities.get(source_key, source_key)),
                _cell(verb),
                _cell(identities.get(target_key, target_key)),
                _cell(location),
                f"source_id={_cell(entry.get('source_id'))}",
                f"graph={_cell(graph_value)}",
                f"origin={_cell(origin_value)}",
            ))
        )
    return lines


def _structured_text(item: Mapping[str, Any], command: str) -> list[str] | None:
    nodes = item.get("nodes")
    edges = item.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return None
    lines = []
    if command == "path" or "found" in item:
        path = item.get("path") if isinstance(item.get("path"), list) else []
        lines.append(
            "\t".join((
                f"found={_cell(item.get('found')).lower()}",
                f"max_depth={_cell(item.get('max_depth'))}",
                f"forward={_cell(item.get('forward')).lower()}",
                f"cycle_safe={_cell(item.get('cycle_safe')).lower()}",
                f"path_length={len(path)}",
                f"nodes={len(nodes)}",
                f"edges={len(edges)}",
            ))
        )
        if path:
            lines.append("path	" + " -> ".join(_cell(value) for value in path))
    else:
        lines.append(
            f"depth={_cell(item.get('depth'))}\tdirection={_cell(item.get('direction'))}"
            f"\tnodes={len(nodes)}\tedges={len(edges)}"
        )
    node_mappings = [node for node in nodes if isinstance(node, Mapping)]
    identities = {
        str(node.get("node_key")): str(node.get("id") or node.get("node_key"))
        for node in node_mappings
        if node.get("node_key")
    }
    lines.extend(_node_text(node) for node in node_mappings)
    edge_mappings = [edge for edge in edges if isinstance(edge, Mapping)]
    for edge in edge_mappings:
        lines.append(_edge_text(edge, identities))
        lines.extend(_provenance_text(edge, identities))
    return lines


def render_text(result: Any) -> str:
    """Render structured query summaries and compact rows; JSON remains lossless."""
    payload = result_payload(result)
    command = str(payload.get("command") or "")
    lines = [f"[{payload['status']}] {command} exit={exit_code_for_status(payload['status'])}"]
    for item in payload.get("results") or []:
        if isinstance(item, Mapping):
            structured = _structured_text(item, command)
            if structured is not None:
                lines.extend(structured)
                continue
            identity = item.get("id") or item.get("node_key") or item.get("path") or item.get("name") or ""
            path = item.get("path") or item.get("db_path") or ""
            status = (item.get("trust") or {}).get("status") if isinstance(item.get("trust"), Mapping) else item.get("status")
            lines.append("\t".join(_cell(value) for value in (identity, path, status or payload["status"])))
        else:
            lines.append(_cell(item))
    for error in payload.get("errors") or []:
        lines.append(_cell(error.get("message") if isinstance(error, Mapping) else error))
    return "\n".join(lines) + "\n"


def exit_code_for_status(status: str) -> int:
    """Canonical query/validation exit mapping shared by CLI and callers."""
    value = str(status)
    try:
        return query_exit_code(QueryStatus(value))
    except ValueError:
        try:
            return exit_code(ValidationStatus(value))
        except ValueError:
            return 3
