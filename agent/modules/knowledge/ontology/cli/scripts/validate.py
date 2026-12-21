#!/usr/bin/env python3
"""Direct docs-ontology validation and optional atomic database build.

Validation always parses Markdown plus ``schema.json`` in memory.  The
persistent SQLite index is never used as a source of truth.  When the
semantic engine is present this entry delegates to it.  A skill-only
install keeps validating here and still rejects a domain digest mismatch.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import inspect
import json
import sys
from pathlib import Path

_REPO_ROOT = (next((p for p in Path(__file__).resolve().parents if (p / 'agent' / 'modules').is_dir()), Path(__file__).resolve().parents[min(4, len(Path(__file__).resolve().parents)-1)]))
_TOOLS_DIR = _REPO_ROOT / "agent/dev/tooling/tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

REPO_ROOT = (next((p for p in Path(__file__).resolve().parents if (p / 'agent' / 'modules').is_dir()), Path(__file__).resolve().parents[min(4, len(Path(__file__).resolve().parents)-1)]))
AGENT_ROOT = REPO_ROOT / "agent"
SCHEMA_PATH = AGENT_ROOT / "modules/knowledge/ontology/model/schemas/schema.json"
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
            "domain_gate": True,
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


_ENGINE_TAIL = Path("knowledge/ontology/engine/cli/main.py")
_LOADER_TAIL = Path("knowledge/ontology/model/src/loader.py")
_ALIGNED = False


def _layout_candidates(tail: Path) -> list[Path]:
    """只认两个固定位置，不沿父目录继续向上找。

    ``parents[3]/modules`` 覆盖仓库里的 ``agent/modules``，以及将来与
    ``skills`` 同级的 ``modules``。``parents[4]/agent/modules`` 只在本文件
    确实位于那棵 ``agent`` 树下时才采用，避免技能装到家目录时碰到别的仓库。
    """
    here = Path(__file__).resolve()
    parents = here.parents
    found: list[Path] = []
    if len(parents) > 3:
        found.append(parents[3] / "modules" / tail)
    if len(parents) > 4:
        agent_root = parents[4] / "agent"
        if here.is_relative_to(agent_root):
            found.append(agent_root / "modules" / tail)
    unique: list[Path] = []
    seen: set[str] = set()
    for path in found:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def _first_file(tail: Path) -> Path | None:
    for path in _layout_candidates(tail):
        if path.is_file():
            return path
    return None


def _engine_cli_path() -> Path | None:
    return _first_file(_ENGINE_TAIL)


def _module_from_path(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ensure_loader_alignment() -> None:
    """两边都在时，垫片的 load_model 必须与 modules loader 同源。缺一则跳过。"""
    global _ALIGNED
    if _ALIGNED:
        return
    shim_path = Path(__file__).resolve().with_name("model_loader.py")
    canonical = _first_file(_LOADER_TAIL)
    if shim_path.is_file() and canonical is not None:
        shim = _module_from_path(shim_path, "docs_ontology_model_loader_align")
        other = _module_from_path(canonical, "ontology_model_loader_align")
        if inspect.getsource(shim.load_model) != inspect.getsource(other.load_model):
            raise RuntimeError(f"{shim_path} load_model diverges from {canonical}")
    _ALIGNED = True


def _load_model():
    shim_path = Path(__file__).resolve().with_name("model_loader.py")
    if not shim_path.is_file():
        raise RuntimeError(f"model loader shim missing: {shim_path}")
    _ensure_loader_alignment()
    module = _module_from_path(shim_path, "docs_ontology_model_loader")
    return module.load_model, module.ModelIntegrityError


def _domain_file(config: dict) -> Path | None:
    doc_root = config.get("doc_root")
    if doc_root is None:
        return None
    domain = Path(doc_root) / "ontology" / "schema.json"
    return domain if domain.is_file() else None


def _domain_digest(path: Path) -> str:
    try:
        data = json.loads(path.read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read domain schema {path}: {exc}") from exc
    extends = data.get("extends") if isinstance(data, dict) else None
    digest = extends.get("sha256") if isinstance(extends, dict) else None
    if not isinstance(digest, str):
        return ""
    return digest


def _print_fail(message: str, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({
            "status": "FAIL",
            "exit_code": 1,
            "error_code": None,
            "messages": [message],
        }, ensure_ascii=False, sort_keys=True))
        return
    print("[FAIL] exit_code=1")
    print(message)


def _reject_bad_domain_digest(config: dict, domain: Path, *, as_json: bool) -> int | None:
    """摘要失配在导入图引擎之前失败，并且不写目录。"""
    model_value = config.get("schema_path")
    model_path = Path(model_value) if model_value else SCHEMA_PATH
    load_model, integrity_error = _load_model()
    try:
        load_model(model_path, _domain_digest(domain))
    except integrity_error as exc:
        _print_fail(str(exc), as_json=as_json)
        return 1
    return None


def _ensure_scripts_path() -> None:
    scripts = str(Path(__file__).resolve().parent)
    if scripts in sys.path:
        sys.path.remove(scripts)
    sys.path.insert(0, scripts)


def _engine_main(path: Path, argv) -> int:
    module = _module_from_path(path, "ontology_engine_cli")
    return module.main(list(argv))


def _skill_local_parser() -> _UsageArgumentParser:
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
    return parser


def _skill_local_main(argv: list[str]) -> int:
    parser = _skill_local_parser()
    args = parser.parse_args(argv)
    _ensure_scripts_path()
    config = _config(args)
    domain = _domain_file(config)
    if domain is not None:
        rejected = _reject_bad_domain_digest(config, domain, as_json=args.json)
        if rejected is not None:
            return rejected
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
        if args.build_db:
            report = pipeline.build_database(config).report
        else:
            report = pipeline.validate_direct(config)
        _print_report(report, as_json=args.json)
        return report.exit_code
    except (OSError, UnicodeError, ValueError, TypeError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({
                "status": "NOT_RUN",
                "exit_code": EXIT_USAGE,
                "error": str(exc),
            }, ensure_ascii=False, sort_keys=True))
        else:
            print(f"[ERROR] {exc}", file=sys.stderr)
        return EXIT_USAGE


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    engine = _engine_cli_path()
    if engine is not None:
        _ensure_loader_alignment()
        if not args or args[0].startswith("-"):
            args = ["validate", *args]
        return _engine_main(engine, args)
    return _skill_local_main(args)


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
        "id": profile.id,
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
    by_full = {str(fm.get("id") or fm["id"]): fm for _path, fm in entities}
    by_local = defaultdict(list)
    path_by_key = {str(fm.get("id") or fm["id"]): path for path, fm in entities}
    for _path, fm in entities:
        by_local[fm["id"]].append(fm)

    def resolve_target(target: str):
        if "/" in target:
            return by_full.get(target)
        candidates = by_local.get(target, [])
        return candidates[0] if len(candidates) == 1 else None

    def type_node(fm: dict):
        key = str(fm.get("id") or fm["id"])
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
        key = str(fm.get("id") or fm["id"])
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
                target_key = str(target_metadata.get("id") or target_metadata["id"])
                if target_metadata.get("perspective") == slice_perspective and target_key not in seen:
                    queue.append(target_metadata)
    return graph
