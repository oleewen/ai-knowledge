"""Load deterministic validation rules from the ontology machine-schema SSOT."""
from __future__ import annotations

import json
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = AGENT_ROOT / "semantics/ontology/schema.json"
_BSD_HIERARCHY_TO_KIND = None


def _schema() -> dict:
    try:
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot load ontology schema {SCHEMA_PATH}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"ontology schema root must be an object: {SCHEMA_PATH}")
    return data


def load_bsd_hierarchy_kinds() -> dict:
    for item in _schema()["classes"]["types"]:
        if item.get("hierarchy") == "BSD":
            return {
                f"BSD-L{level['level']}": f"BSD{level['level']}"
                for level in item.get("levels", [])
            }
    return {}


def normalize_kind(h: str) -> str:
    global _BSD_HIERARCHY_TO_KIND
    if _BSD_HIERARCHY_TO_KIND is None:
        _BSD_HIERARCHY_TO_KIND = load_bsd_hierarchy_kinds()
    value = h.strip()
    return _BSD_HIERARCHY_TO_KIND.get(value, value)


def load_inverse() -> dict:
    inv = {}
    for verb in _schema()["properties"]["verbs"]:
        inv[verb["verb"]] = verb["reverse"]
        inv[verb["reverse"]] = verb["verb"]
    return inv


def load_required() -> dict:
    schema = _schema()
    relation_names = {
        item["verb"] for item in schema["properties"]["verbs"]
    } | {
        item["reverse"] for item in schema["properties"]["verbs"]
    }
    out = {}
    for hierarchy, spec in schema["profiles"]["entity"]["fields"].items():
        required = []
        for field in spec.get("required", []):
            name = field.split("→", 1)[0].strip()
            if name in relation_names:
                required.append(name)
        out[normalize_kind(hierarchy)] = required
    return out


def load_forward() -> dict:
    schema = _schema()
    relations = schema["relations"]
    forward = {}
    for item in schema["properties"]["verbs"]:
        verb = item["verb"]
        edges = []
        for edge in relations.get("allowed_edges", {}).get(verb, []):
            if "→" not in str(edge):
                continue
            source, target = str(edge).split("→", 1)
            edges.append((normalize_kind(source), normalize_kind(target)))
        forward[verb] = edges
    return forward


def load_allowed() -> dict:
    forward = load_forward()
    inverse = load_inverse()
    allowed = {verb: set(edges) for verb, edges in forward.items()}
    for verb, edges in forward.items():
        allowed[inverse[verb]] = {(target, source) for source, target in edges}
    for edge in _schema()["relations"].get("forbidden_edges", []):
        verb = edge["verb"]
        if verb in allowed:
            allowed[verb].discard((normalize_kind(edge["source"]), normalize_kind(edge["target"])))
    return allowed


def load_one_to_one() -> set:
    out = set()
    for rule in _schema()["cardinality"].get("one_to_one", []):
        out.add((normalize_kind(rule["source"]), rule["verb"], normalize_kind(rule["target"])))
    return out


def load_cross_layer_backwrite() -> set:
    return {
        (normalize_kind(item["source"]), item["verb"], normalize_kind(item["target"]))
        for item in _schema()["relations"].get("cross_layer_backwrite", [])
    }


def load_cross_layer_oneside() -> set:
    return {
        (normalize_kind(item["source"]), item["verb"], normalize_kind(item["target"]))
        for item in _schema()["relations"].get("cross_layer_oneside", [])
    }


def load_scope_to_bsd_kind() -> dict:
    """Derive layer_scope -> normalized BSD kind from abstract BSD levels."""
    for item in _schema()["classes"]["types"]:
        if item.get("hierarchy") == "BSD":
            return {level["layer"]: f"BSD{level['level']}" for level in item.get("levels", [])}
    return {}
