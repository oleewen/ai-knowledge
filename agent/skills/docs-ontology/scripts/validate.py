#!/usr/bin/env python3
"""Direct docs-ontology validation and optional atomic database build.

Validation always parses Markdown plus ``schema.json`` in memory.  The
persistent SQLite index is never used as a source of truth.
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
_TOOLS_DIR = _REPO_ROOT / "agent/scripts/tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

REPO_ROOT = Path(__file__).resolve().parents[4]
AGENT_ROOT = REPO_ROOT / "agent"
SCHEMA_PATH = AGENT_ROOT / "semantics/ontology/schema.json"
EXIT_USAGE = 3


def _layer_names(path: Path = SCHEMA_PATH) -> tuple[str, ...]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ()
    layers = data.get("classes", {}).get("layers", []) if isinstance(data, dict) else []
    if not isinstance(layers, list) or not all(isinstance(item, str) and item for item in layers):
        return ()
    return tuple(layers)


try:
    from rdflib import Namespace as _Namespace
    AK = _Namespace("https://ai-knowledge.local/ontology#")
except (ImportError, ModuleNotFoundError):  # dependency gate reports NOT_RUN
    AK = None


class _UsageArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def _config(args: argparse.Namespace) -> dict:
    if args.docs_dir:
        doc_root = Path(args.docs_dir).expanduser().resolve()
        return {
            "repo_root": doc_root.parent,
            "doc_root": doc_root,
            "knowledge_root": doc_root / "knowledge",
            "schema_path": args.schema,
            "perspective": args.perspective,
            "skip_examples": args.skip_examples,
        }
    schema_path = Path(args.schema) if args.schema else SCHEMA_PATH
    return {
        "repo_root": REPO_ROOT,
        "doc_roots": [REPO_ROOT / layer for layer in _layer_names(schema_path)],
        "schema_path": schema_path,
        "perspective": args.perspective,
        "skip_examples": args.skip_examples,
    }


def _dependency_gate() -> tuple[bool, tuple[str, ...]]:
    try:
        pipeline = importlib.import_module("ontology.pipeline")
    except (ImportError, ModuleNotFoundError) as exc:
        return False, (str(exc),)
    return pipeline.dependencies_available()


def _print_report(report, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({
            "status": report.status.value,
            "exit_code": report.exit_code,
            "messages": list(report.messages),
            "error_code": "DEPENDENCY_MISSING" if any("DEPENDENCY_MISSING" in message for message in report.messages) else None,
        }, ensure_ascii=False, sort_keys=True))
        return
    print(f"[{report.status.value}] exit_code={report.exit_code}")
    for message in report.messages:
        print(message)


def main(argv=None) -> int:
    parser = _UsageArgumentParser(description="docs-ontology 直接校验（Markdown + schema.json）")
    parser.add_argument("--skip-examples", action="store_true", help="跳过 *EXAMPLE* 占位实体")
    parser.add_argument(
        "--perspective",
        default="data",
        choices=["business", "product", "application", "data", "technical"],
        help="SHACL 视角（默认 data）",
    )
    parser.add_argument("--docs-dir", help="单库 DOC_DIR；缺省校验仓库四层")
    parser.add_argument("--schema", help="schema.json 路径")
    parser.add_argument("--build-db", action="store_true", help="校验通过后原子构建 SQLite")
    parser.add_argument("--json", action="store_true", help="输出稳定 JSON")
    args = parser.parse_args(argv)

    available, missing = _dependency_gate()
    if not available:
        if args.json:
            print(json.dumps({
                "status": "NOT_RUN",
                "exit_code": 2,
                "error_code": "DEPENDENCY_MISSING",
                "missing": list(missing),
            }, ensure_ascii=False, sort_keys=True))
        else:
            print(f"[NOT_RUN] DEPENDENCY_MISSING: {', '.join(missing)}", file=sys.stderr)
        return 2

    try:
        pipeline = importlib.import_module("ontology.pipeline")
        config = _config(args)
        if args.build_db:
            result = pipeline.build_database(config)
            report = result.report
        else:
            report = pipeline.validate_direct(config)
        _print_report(report, as_json=args.json)
        return report.exit_code
    except (OSError, UnicodeError, ValueError, TypeError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({"status": "NOT_RUN", "exit_code": EXIT_USAGE, "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        else:
            print(f"[ERROR] {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------------------
# Legacy ABox compatibility surface
# ---------------------------------------------------------------------------
# The pipeline above is the supported validation path.  These helpers remain
# importable for existing callers and migration tests that construct a small
# in-memory ABox from already-flattened profile dictionaries.

def flatten_profile(metadata: dict) -> dict:
    from collections import defaultdict
    from knowledge_validation.ontology_profile import parse_ontology_profile

    ontology = metadata.get("ontology")
    if not isinstance(ontology, dict):
        return dict(metadata)
    profile = parse_ontology_profile({"ontology": ontology})
    flattened = dict(metadata)
    flattened.update(ontology)
    flattened.update({
        "id": profile.local_id,
        "full_id": profile.full_id,
        "perspective": profile.perspective,
        "layer_scope": profile.layer_scope,
        "hierarchy": profile.hierarchy,
    })
    if profile.hierarchy.startswith("BSD-L"):
        flattened["level"] = int(profile.hierarchy.rsplit("L", 1)[-1])
    return flattened


def _legacy_read_frontmatter(path: Path):
    import re
    import yaml

    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not match:
        return None
    try:
        metadata = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return None
    return flatten_profile(metadata) if isinstance(metadata, dict) else None


def iter_entity_files():
    output = []
    for layer in _layer_names():
        root = REPO_ROOT / layer / "knowledge"
        if not root.exists():
            continue
        for path in root.rglob("*.md"):
            if "chapters" in path.parts or "overview" in path.parts:
                continue
            metadata = _legacy_read_frontmatter(path)
            if metadata and metadata.get("hierarchy") and metadata.get("id"):
                output.append((path, metadata))
    return output


def _legacy_extract_targets(value: str) -> list[str]:
    import re

    link = re.compile(r"\[([^\]]+)\]\([^)]*\)")
    output = []
    for token in re.split(r"[,\s]+", value.strip()):
        token = token.strip()
        if not token:
            continue
        match = link.search(token)
        output.append(match.group(1) if match else token)
    return output


def _legacy_parse_relations(text: str) -> list[tuple[str, str]]:
    import re

    relation = re.compile(r"^\s*-\s*([a-z_]+)\s*:\s*(.*)$")
    output = []
    in_body = False
    current_verb = None
    for raw in text.splitlines():
        stripped = raw.strip()
        if raw.startswith("## "):
            in_body = stripped in ("## 关系", "## 跨视角")
            current_verb = None
            continue
        if not in_body:
            continue
        match = relation.match(raw)
        if match:
            current_verb = match.group(1)
            rest = match.group(2).strip()
            if rest:
                output.extend((current_verb, target) for target in _legacy_extract_targets(rest))
            continue
        if current_verb and stripped.startswith("- "):
            output.extend((current_verb, target) for target in _legacy_extract_targets(stripped[2:]))
    return output


def build_abox(entities: list[tuple[Path, dict]], slice_perspective: str):
    from collections import defaultdict
    from rdflib import Graph, Literal, Namespace
    from rdflib.namespace import RDF, XSD

    AK = Namespace("https://ai-knowledge.local/ontology#")
    from ontology.schema import layer_ranks, load_schema
    rank = layer_ranks(load_schema(SCHEMA_PATH))
    graph = Graph()
    graph.bind("ak", AK)
    by_full = {str(fm.get("full_id") or fm["id"]): fm for _path, fm in entities}
    by_local = defaultdict(list)
    path_by_key = {str(fm.get("full_id") or fm["id"]): path for path, fm in entities}
    for _path, fm in entities:
        by_local[fm["id"]].append(fm)

    def resolve_target(target: str):
        if "/" in target:
            return by_full.get(target)
        candidates = by_local.get(target, [])
        return candidates[0] if len(candidates) == 1 else None

    def type_node(fm: dict):
        key = str(fm.get("full_id") or fm["id"])
        node = AK[key]
        if (node, RDF.type, AK.Entity) in graph:
            return
        graph.add((node, RDF.type, AK.Entity))
        graph.add((node, RDF.type, AK[fm["hierarchy"]]))
        layer = rank.get(fm.get("layer_scope"))
        if layer is not None:
            graph.add((node, AK.layerRank, Literal(layer, datatype=XSD.integer)))
        if "level" in fm:
            graph.add((node, AK.level, Literal(fm["level"], datatype=XSD.integer)))
        graph.add((node, AK.id, Literal(fm["id"])))

    queue = [fm for _path, fm in entities if fm.get("perspective") == slice_perspective]
    seen = set()
    while queue:
        fm = queue.pop(0)
        key = str(fm.get("full_id") or fm["id"])
        if key in seen:
            continue
        seen.add(key)
        type_node(fm)
        path = path_by_key.get(key)
        if not path:
            continue
        for verb, target in _legacy_parse_relations(path.read_text(encoding="utf-8")):
            graph.add((AK[key], AK[verb], AK[target]))
            target_metadata = resolve_target(target)
            if target_metadata:
                type_node(target_metadata)
                target_key = str(target_metadata.get("full_id") or target_metadata["id"])
                if target_metadata.get("perspective") == slice_perspective and target_key not in seen:
                    queue.append(target_metadata)
    return graph
