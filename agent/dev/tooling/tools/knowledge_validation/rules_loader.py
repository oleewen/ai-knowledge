"""Load deterministic validation rules from the ontology machine-schema SSOT."""
from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path

def _discover_agent_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__)).resolve().parent
    markers = (
        "dev/migrations/ontology-v1/fixtures/schema.json",
        "modules/knowledge/ontology/model/schemas/schema.json",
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
SCHEMA_PATH = AGENT_ROOT / "dev/migrations/ontology-v1/fixtures/schema.json"
# v1 规则的原始字节。换行变化即失败。不自动改读 modules/.../schemas/schema.json 的 v2。
EXPECTED_SCHEMA_SHA256 = "23292be01c41ca8d97aea8f5202b1ae5b312f2f204cb018b8fd40914d0c44268"
_BSD_HIERARCHY_TO_KIND = None
_LOAD_MODEL = None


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
    # 安装只复制 scripts/。垫片与本文件同目录，不依赖 modules/。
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
    try:
        data = _load_model()(SCHEMA_PATH, EXPECTED_SCHEMA_SHA256)
    except (OSError, UnicodeError, ValueError) as exc:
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
