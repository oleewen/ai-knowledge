"""Load deterministic validation rules from the ontology machine-schema SSOT.

Default routing is v2. The v1 fixture is available only through the explicit
``load_historical_v1`` / ``_schema_v1`` path; missing v2 never falls back.
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
from pathlib import Path


def _discover_agent_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__)).resolve().parent
    markers = (
        "modules/knowledge/ontology/model/schemas/schema.json",
        "dev/migrations/ontology-v1/fixtures/schema.json",
        "modules/knowledge/federation/src/operations.py",
    )
    for path in (cur, *cur.parents):
        if any((path / marker).is_file() for marker in markers):
            return path
        if (path / "scripts").is_dir() and (
            (path / "modules").is_dir() or (path / "dev").is_dir() or (path / "skills").is_dir()
        ):
            return path
    raise RuntimeError(f"cannot locate agent root from {cur}")


AGENT_ROOT = _discover_agent_root()
SCHEMA_PATH = AGENT_ROOT / "modules/knowledge/ontology/model/schemas/schema.json"
V1_SCHEMA_PATH = AGENT_ROOT / "dev/migrations/ontology-v1/fixtures/schema.json"
V1_SCHEMA_SHA256 = "23292be01c41ca8d97aea8f5202b1ae5b312f2f204cb018b8fd40914d0c44268"
_BSD_HIERARCHY_TO_KIND = None
_LOAD_MODEL = None
_CURRENT_SCHEMA_PATH = SCHEMA_PATH
_CURRENT_EXPECTED_SHA256 = ""


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _select(v1: bool = False) -> None:
    global SCHEMA_PATH, EXPECTED_SCHEMA_SHA256, _CURRENT_SCHEMA_PATH, _CURRENT_EXPECTED_SHA256
    global _BSD_HIERARCHY_TO_KIND, _LOAD_MODEL
    if v1:
        path = V1_SCHEMA_PATH
        expected = V1_SCHEMA_SHA256
        if not path.is_file():
            raise RuntimeError(f"v1 historical model missing: {path}")
        if _digest(path) != expected:
            raise RuntimeError(f"v1 historical model digest mismatch: {path}")
        SCHEMA_PATH = path
        EXPECTED_SCHEMA_SHA256 = expected
    else:
        path = AGENT_ROOT / "modules/knowledge/ontology/model/schemas/schema.json"
        if not path.is_file():
            raise RuntimeError(f"v2 ontology model missing: {path}")
        SCHEMA_PATH = path
        EXPECTED_SCHEMA_SHA256 = _digest(path)
    _CURRENT_SCHEMA_PATH = SCHEMA_PATH
    _CURRENT_EXPECTED_SHA256 = EXPECTED_SCHEMA_SHA256
    _BSD_HIERARCHY_TO_KIND = None
    _LOAD_MODEL = None


EXPECTED_SCHEMA_SHA256 = _digest(SCHEMA_PATH) if SCHEMA_PATH.is_file() else ""


def _module_from_path(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load ontology schema {SCHEMA_PATH}: missing {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_model():
    global _LOAD_MODEL
    if _LOAD_MODEL is not None:
        return _LOAD_MODEL
    shim_path = Path(__file__).resolve().with_name("model_loader.py")
    shim = _module_from_path(shim_path, "knowledge_validation_model_loader")
    modules_path = AGENT_ROOT / "modules/knowledge/ontology/model/src/loader.py"
    if modules_path.is_file():
        canonical = _module_from_path(modules_path, "ontology_model_loader")
        if inspect.getsource(shim.load_model) != inspect.getsource(canonical.load_model):
            raise RuntimeError(
                f"cannot load ontology schema {SCHEMA_PATH}: {shim_path} load_model diverges from {modules_path}"
            )
    _LOAD_MODEL = shim.load_model
    return _LOAD_MODEL


def _schema() -> dict:
    if not _CURRENT_SCHEMA_PATH.is_file():
        raise RuntimeError(f"cannot load ontology schema {_CURRENT_SCHEMA_PATH}: missing")
    try:
        data = _load_model()(_CURRENT_SCHEMA_PATH, _CURRENT_EXPECTED_SHA256 or EXPECTED_SCHEMA_SHA256)
    except (OSError, UnicodeError, ValueError) as exc:
        raise RuntimeError(f"cannot load ontology schema {_CURRENT_SCHEMA_PATH}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"ontology schema root must be an object: {_CURRENT_SCHEMA_PATH}")
    return data


def load_historical_v1() -> None:
    """Explicit historical route. Default callers never use this fallback."""
    _select(v1=True)


def use_current_model() -> None:
    """Switch back to the installed v2 source."""
    _select(v1=False)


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
    return _BSD_HIERARCHY_TO_KIND.get(h.strip(), h.strip())


def _relation_defs(schema: dict) -> dict[str, dict]:
    """Normalize v1 and v2 relation declarations.

    v1 stores a list under properties.verbs; v2 stores a mapping under
    properties.relations and derives reverse names from relation metadata.
    """
    props = schema.get("properties") or {}
    raw = props.get("verbs")
    if isinstance(raw, list):
        return {str(item["verb"]): item for item in raw if isinstance(item, dict) and item.get("verb")}
    relations = props.get("relations")
    if isinstance(relations, dict):
        out = {}
        for name, value in relations.items():
            if isinstance(value, dict) and isinstance(value.get("properties"), dict):
                out[str(name)] = dict(value.get("properties") or {})
            else:
                out[str(name)] = dict(value or {})
        return out
    return {}


def _relation_names(schema: dict) -> list[str]:
    return list(_relation_defs(schema).keys())


def load_inverse() -> dict:
    schema = _schema()
    defs = _relation_defs(schema)
    v1 = (schema.get("properties") or {}).get("verbs")
    inv = {}
    if isinstance(v1, list):
        for item in v1:
            if isinstance(item, dict) and item.get("verb") and item.get("reverse"):
                inv[str(item["verb"])] = str(item["reverse"])
                inv[str(item["reverse"])] = str(item["verb"])
        return inv
    # v2 relation defs: explicit reverse when present; otherwise preserve
    # deterministic identity map for verbs that are self-described.
    for name, item in defs.items():
        reverse = item.get("reverse") if isinstance(item, dict) else None
        if reverse:
            inv[name] = str(reverse)
            inv[str(reverse)] = name
        else:
            inv[name] = name
    return inv


def load_required() -> dict:
    schema = _schema()
    field_names = set(_relation_defs(schema)) | set(load_inverse())
    allowed = (schema.get("relations") or {}).get("allowed_edges") or {}
    if isinstance(allowed, dict):
        field_names.update(str(name) for name in allowed)
    out = {}
    entity_profile = (schema.get("profiles") or {}).get("entity") or {}
    fields = entity_profile.get("fields") or {}
    hierarchy_fields = entity_profile.get("hierarchy_fields") or {}
    if isinstance(fields, dict) and not isinstance(fields.get("meta"), list):
        iterable = fields.items()
    else:
        iterable = hierarchy_fields.items()
    for hierarchy, spec in iterable:
        if not isinstance(spec, dict):
            continue
        required = []
        for field in spec.get("required", []):
            name = str(field).split("→", 1)[0].strip()
            if name in field_names:
                required.append(name)
        out[normalize_kind(hierarchy)] = required
    return out


def load_forward() -> dict:
    schema = _schema()
    relations = schema["relations"]
    forward = {}
    for verb, item in _relation_defs(schema).items():
        item = item if isinstance(item, dict) else {}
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
    for item in _schema()["classes"]["types"]:
        if item.get("hierarchy") == "BSD":
            return {level["layer"]: f"BSD{level['level']}" for level in item.get("levels", [])}
    return {}
