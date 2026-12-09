"""从 SSOT 内嵌 YAML 块加载确定性校验规则表（消除硬编码双源）。"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_FILES = {
    "vocabulary": REPO_ROOT / "agent/semantics/governance/glossary.md",
    "relations": REPO_ROOT / "agent/semantics/schema/relations.md",
    "cardinality": REPO_ROOT / "agent/semantics/governance/governance.md",
    "fields": REPO_ROOT / "agent/semantics/schema/perspective-meta.md",
}
NON_RELATION_FIELDS = {"level", "kind", "domain", "maven_coordinates"}
FORWARD_VERBS = ("parent", "implements_to", "maps_to", "supports_to", "uses_to", "depends_to")


def _block(tag: str) -> dict:
    import json  # stdlib：核心路径零外部依赖
    path = SCHEMA_FILES[tag]
    text = path.read_text(encoding="utf-8")
    m = re.search(r"<!-- ai-knowledge:schema:" + tag + r" -->\s*```json\s*\n(.*?)```", text, re.S)
    if not m:
        raise RuntimeError(f"schema block {tag} not found in {path}")
    return json.loads(m.group(1))


def normalize_kind(h: str) -> str:
    return {"BSD-L1": "BSD1", "BSD-L2": "BSD2", "BSD-L3": "BSD3"}.get(h.strip(), h.strip())


def load_inverse() -> dict:
    inv = {}
    for v in _block("relations")["verbs"]:
        inv[v["verb"]] = v["reverse"]
        inv[v["reverse"]] = v["verb"]
    return inv


def load_required() -> dict:
    out = {}
    for h, spec in _block("fields")["fields"].items():
        req = []
        for f in spec.get("required", []):
            name = f.split("→", 1)[0].strip()
            if name not in NON_RELATION_FIELDS:
                req.append(name)
        out[normalize_kind(h)] = req
    return out


def load_forward() -> dict:
    rel = _block("relations")
    forward = {}
    for verb in FORWARD_VERBS:
        edges = []
        for e in rel.get("allowed_edges", {}).get(verb, []):
            if "→" not in str(e):
                continue
            a, b = str(e).split("→", 1)
            edges.append((normalize_kind(a), normalize_kind(b)))
        forward[verb] = edges
    return forward


def load_allowed() -> dict:
    forward = load_forward()
    inverse = load_inverse()
    allowed = {v: set(es) for v, es in forward.items()}
    for v, es in forward.items():
        allowed[inverse[v]] = {(b, a) for a, b in es}
    for fe in _block("relations").get("forbidden_edges", []):
        verb = fe["verb"]
        if verb in allowed:
            allowed[verb].discard((normalize_kind(fe["source"]), normalize_kind(fe["target"])))
    return allowed


def load_one_to_one() -> set:
    out = set()
    for r in _block("cardinality")["cardinality"].get("one_to_one", []):
        out.add((normalize_kind(r["source"]), r["verb"], normalize_kind(r["target"])))
    return out


def load_cross_layer_backwrite() -> set:
    return {
        (normalize_kind(x["source"]), x["verb"], normalize_kind(x["target"]))
        for x in _block("relations").get("cross_layer_backwrite", [])
    }


def load_cross_layer_oneside() -> set:
    return {
        (normalize_kind(x["source"]), x["verb"], normalize_kind(x["target"]))
        for x in _block("relations").get("cross_layer_oneside", [])
    }


def load_scope_to_bsd_kind() -> dict:
    """layer_scope -> BSD1/2/3，从 vocabulary 的 BSD levels 派生。"""
    for item in _block("vocabulary")["types"]:
        if item.get("hierarchy") == "BSD":
            return {lv["layer"]: f"BSD{lv['level']}" for lv in item.get("levels", [])}
    return {}
