"""SHACL-first validation, OWL-RL, closure checks, and atomic persistence."""
from __future__ import annotations

import hashlib
import importlib
import json
from dataclasses import dataclass, replace

from pathlib import Path
from typing import Any, Iterable, Mapping

from .compose import CompositionError, compose_schemas, validate_extension
from .errors import ConfigError
from .model import GraphIRI, Quad, Source, Term, TermKind, unique_sources
from .schema import (
    build_id as schema_build_id,
    domain_schema_report,
    load_domain_schema,
    schema_source_hash,
)
from .status import ValidationReport, ValidationStatus, aggregate_status

REQUIRED_DEPENDENCIES = ("rdflib", "pyshacl", "owlrl", "pyparsing", "yaml")
AGENT_ROOT = Path(__file__).resolve().parents[4]
REPO_ROOT = Path(__file__).resolve().parents[5]
SCHEMA_PATH = AGENT_ROOT / "modules/knowledge/ontology/model/schemas/schema.json"


def dependencies_available() -> tuple[bool, tuple[str, ...]]:
    """Return import status for every graph-engine dependency."""
    missing = []
    for name in REQUIRED_DEPENDENCIES:
        try:
            importlib.import_module(name)
        except (ImportError, ModuleNotFoundError):
            missing.append(name)
    return not missing, tuple(missing)


def _merge_reports(*reports: ValidationReport | ValidationStatus | None) -> ValidationReport:
    values = []
    messages = []
    for report in reports:
        if report is None:
            continue
        if isinstance(report, ValidationStatus):
            values.append(report)
            messages.append(f"status: {report.value}")
        else:
            values.append(report.status)
            messages.extend(report.messages)
    return ValidationReport(aggregate_status(values), tuple(sorted(messages)))


def _domain_doc_dir(config: Any) -> Path | None:
    """Return the explicit DOC_DIR that owns the domain ontology schema.

    Only an explicitly configured ``doc_root`` (``--docs-dir``) identifies a
    single domain ontology home.  ``repo_root`` / ``doc_roots`` do not: the
    four-layer layout has no single ``{DOC_DIR}/ontology/schema.json``, so the
    domain gate is deferred to the per-library wiring (Task 4/5) there.
    """
    if not isinstance(config, Mapping):
        return None
    if not config.get("domain_gate"):
        return None
    if config.get("doc_root"):
        return Path(config["doc_root"])
    if config.get("bundle"):
        return Path(config["bundle"])
    return None


def _domain_gate(config: Any) -> ValidationReport | None:
    """Return ``NOT_RUN`` when ``{DOC_DIR}/ontology/schema.json`` is absent."""
    doc_dir = _domain_doc_dir(config)
    if doc_dir is None:
        return None
    report = domain_schema_report(doc_dir)
    if report.status == ValidationStatus.NOT_RUN:
        return report
    return None


def _schema_path(config: Any) -> Path:
    if isinstance(config, Mapping) and config.get("schema_path"):
        return Path(config["schema_path"])
    if isinstance(config, Mapping) and (config.get("repo_root") or config.get("repo")):
        candidate = Path(config.get("repo_root") or config.get("repo")) / "agent/modules/knowledge/ontology/model/schemas/schema.json"
        if candidate.is_file():
            return candidate
        return SCHEMA_PATH
    return SCHEMA_PATH


def _load_schema(config: Any):
    from .schema import Schema, load_schema, validate_schema
    if isinstance(config, Mapping) and config.get("schema") is not None:
        value = config["schema"]
        if hasattr(value, "data"):
            return value
        if isinstance(value, Mapping):
            validate_schema(value)
            schema_path = config.get("schema_path", SCHEMA_PATH) if isinstance(config, Mapping) else SCHEMA_PATH
            return Schema(data=value, path=Path(schema_path))
    path = _schema_path(config)
    if not path.is_file():
        raise ConfigError(f"meta ontology schema not found: {path}")
    return load_schema(path)


def _schema_layers(config: Any) -> tuple[str, ...]:
    """Read layer order from the machine schema, never from a host list."""
    value = config.get("schema") if isinstance(config, Mapping) else None
    if hasattr(value, "data"):
        value = value.data
    if isinstance(value, Mapping):
        data = value
    else:
        try:
            data = json.loads(_schema_path(config).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return ()
    layers = data.get("classes", {}).get("layers", []) if isinstance(data, Mapping) else []
    if not isinstance(layers, list) or not all(isinstance(item, str) and item for item in layers):
        return ()
    return tuple(layers)


def _doc_roots(config: Any) -> list[Path]:
    if isinstance(config, Mapping) and config.get("bundle") and not config.get("doc_root") and not config.get("doc_roots"):
        return [Path(config["bundle"])]
    if isinstance(config, Mapping) and config.get("doc_roots"):
        return [Path(item) for item in config["doc_roots"]]
    if isinstance(config, Mapping) and config.get("doc_root"):
        return [Path(config["doc_root"])]
    repo = Path(config["repo_root"]) if isinstance(config, Mapping) and config.get("repo_root") else REPO_ROOT
    return [repo / layer for layer in _schema_layers(config)]


def _bundle_config(config: Any) -> dict[str, Any]:
    values = dict(config) if isinstance(config, Mapping) else {}
    values.setdefault("repo_root", values.get("repo", REPO_ROOT))
    if values.get("bundle") and not values.get("doc_root") and not values.get("doc_roots"):
        values["doc_root"] = Path(values["bundle"])
        values["knowledge_root"] = Path(values["bundle"]) / "knowledge"
    values.setdefault("doc_roots", _doc_roots(values))
    return values


def _db_path(config: Any) -> Path:
    if isinstance(config, Mapping) and config.get("db_path"):
        return Path(config["db_path"]).expanduser()
    roots = _doc_roots(config)
    if not roots:
        raise ValueError("没有可用的 DOC_DIR")
    root = roots[0]
    if not root.is_absolute():
        root = Path((config or {}).get("repo_root", REPO_ROOT)) / root
    return root.resolve() / ".knowledge-index" / "knowledge.sqlite3"


def _load_direct_bundle(config: Any):
    from .graph import build_graph_bundle
    schema = _load_schema(config)
    graph_schema = schema
    doc_dir = _domain_doc_dir(config)
    if doc_dir is not None:
        domain = load_domain_schema(doc_dir)
        report = validate_extension(schema, domain)
        if report.status != ValidationStatus.PASS:
            raise CompositionError(report)
        graph_schema = compose_schemas(schema, domain)
    return build_graph_bundle(_bundle_config(config), graph_schema, None), graph_schema


def run_owlrl(*args, **kwargs):
    """Compatibility seam so pipeline order can be tested without RDF imports."""
    from .inference import run_owlrl as implementation
    return implementation(*args, **kwargs)


def run_shacl(ontology, asserted, shapes) -> ValidationReport:
    """Validate only ``ontology + asserted``; inferred/federation stay out."""
    try:
        from pyshacl import validate
    except (ImportError, ModuleNotFoundError):
        return ValidationReport(ValidationStatus.NOT_RUN, ("DEPENDENCY_MISSING: pyshacl",))
    from rdflib import Graph
    data = Graph()
    for triple in ontology:
        data.add(triple)
    for triple in asserted:
        data.add(triple)
    conforms, _, report_text = validate(data, shacl_graph=shapes, inference="none", abort_on_first=False)
    lines = tuple(sorted(str(report_text).splitlines()))
    if not conforms:
        return ValidationReport(ValidationStatus.FAIL, lines or ("SHACL 未通过",))
    return ValidationReport(ValidationStatus.PASS, ("SHACL 通过",))


def _term(value):
    from rdflib import Literal, URIRef
    if isinstance(value, Literal):
        return Term(TermKind.LITERAL, str(value), str(value.datatype) if value.datatype else None, value.language)
    if isinstance(value, URIRef):
        return Term(TermKind.IRI, str(value))
    return Term(TermKind.BLANK, str(value))


def _quad(graph: GraphIRI, triple: tuple, sources: Iterable[Source], origin: str) -> Quad:
    return Quad(graph, _term(triple[0]), _term(triple[1]), _term(triple[2]), tuple(sources), origin=origin)


def _schema_hash(schema: Any) -> str:
    from .compose import ComposedSchema
    if isinstance(schema, ComposedSchema):
        return schema.source_hash
    path = Path(getattr(schema, "path", SCHEMA_PATH))
    if path.is_file():
        return schema_source_hash(path)
    data = schema.data if hasattr(schema, "data") else schema
    algorithm = str(data.get("build", {}).get("source_hash_algorithm", "sha256"))
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.new(algorithm, payload).hexdigest()


def _build_id(schema: Any, sources: Iterable[Source]) -> str:
    data = schema.data if hasattr(schema, "data") else schema
    algorithm = str(data.get("build", {}).get("source_hash_algorithm", "sha256"))
    source_values = sorted({source.source_hash for source in sources})
    source_hash = hashlib.new(algorithm, "\0".join(source_values).encode("utf-8")).hexdigest()
    return schema_build_id(schema, source_hash)


def _quad_sort_key(quad: Quad) -> str:
    return "\0".join((quad.graph.value, quad.subject.value, quad.predicate.value, quad.object.value, quad.origin))


def _all_quads(bundle, inferred_result) -> tuple[list[Quad], list[Any]]:
    from .graph import schema_source
    quads: list[Quad] = []
    source_map = bundle.source_map
    schema_row = schema_source(bundle.schema) if getattr(bundle, "schema", None) is not None else None
    for graph, graph_iri, origin in (
        (bundle.meta, GraphIRI.META, "asserted"),
        (bundle.domain, GraphIRI.DOMAIN, "asserted"),
        (bundle.asserted, GraphIRI.ASSERTED, "asserted"),
        (bundle.federation, GraphIRI.FEDERATION, "federation"),
    ):
        for triple in sorted(graph, key=lambda item: tuple(str(part) for part in item)):
            sources = source_map.get(triple, ())
            if not sources and graph_iri in {GraphIRI.META, GraphIRI.DOMAIN} and schema_row is not None:
                sources = (schema_row,)
            if not sources:
                raise ValueError(f"quad 缺少 source: {triple!r}")
            quads.append(_quad(graph_iri, triple, sources, origin))
    records = []
    for record in inferred_result.provenance:
        sources = record.sources
        target_quad = _quad(GraphIRI.INFERRED, record.triple, sources, "inferred")
        premise_quads = []
        for premise in sorted(record.premises, key=lambda item: tuple(str(part) for part in item)):
            premise_sources = source_map.get(premise, ())
            if not premise_sources and premise in bundle.ontology and schema_row is not None:
                premise_sources = (schema_row,)
            if not premise_sources:
                raise ValueError(f"推理前提缺少 source: {premise!r}")
            if premise in bundle.meta:
                premise_graph = GraphIRI.META
            elif premise in bundle.domain:
                premise_graph = GraphIRI.DOMAIN
            else:
                premise_graph = GraphIRI.ASSERTED
            premise_quads.append(_quad(premise_graph, premise, premise_sources, "asserted"))
        record.target_quad = target_quad
        record.premise_quads = tuple(premise_quads)
        quads.append(target_quad)
        records.append(record)
    return sorted(quads, key=_quad_sort_key), records


def persist_build(config: Any, bundle, schema: Any, inferred_result: Any, build_id: str):
    """Persist all graph roles and provenance in one atomic SQLite replacement."""
    from .store import build_asserted_store
    quads, records = _all_quads(bundle, inferred_result)
    return build_asserted_store(
        _bundle_config(config),
        schema,
        tuple(quads),
        _db_path(config),
        inferences=tuple(records),
        build_id=build_id,
    )


@dataclass(frozen=True)
class BuildBundle:
    """In-memory result of graph build plus SHACL/inference/closure reports."""

    graph: Any
    shacl: ValidationReport | None = None
    inference: Any = None
    closure: ValidationReport | None = None


@dataclass(frozen=True)
class BuildResult:
    status: ValidationStatus
    db_path: Path
    build_id: str | None
    schema_hash: str | None
    source_hash: str | None
    graph_bundle: Any
    inferred_result: Any
    report: ValidationReport
    quad_count: int = 0


def _evaluate(config: Any, *, persist: bool = False) -> BuildResult:
    available, missing = dependencies_available()
    if not available:
        report = ValidationReport(ValidationStatus.NOT_RUN, ("DEPENDENCY_MISSING: " + ", ".join(missing),))
        return BuildResult(report.status, _db_path(config), None, None, None, None, None, report)
    try:
        loaded = _load_direct_bundle(config)
    except CompositionError as exc:
        return BuildResult(
            exc.report.status,
            _db_path(config),
            None,
            None,
            None,
            None,
            None,
            exc.report,
        )
    if isinstance(loaded, tuple):
        bundle, schema = loaded
    else:
        bundle, schema = loaded, getattr(loaded, "schema", None)
    if not getattr(bundle, "entities", None):
        zero_status = ValidationStatus.FAIL if bundle.report.status == ValidationStatus.FAIL else ValidationStatus.NOT_RUN
        report = _merge_reports(bundle.report, ValidationReport(zero_status, ("零实体：未运行",)))
        return BuildResult(report.status, _db_path(config), None, _schema_hash(schema), None, bundle, None, report)
    shacl_report = run_shacl(bundle.ontology, bundle.asserted, getattr(bundle, "shapes", bundle.ontology))
    if shacl_report.status != ValidationStatus.PASS:
        report = _merge_reports(bundle.report, shacl_report)
        return BuildResult(report.status, _db_path(config), None, _schema_hash(schema), None, bundle, None, report)
    if bundle.report.status in {ValidationStatus.FAIL, ValidationStatus.NOT_RUN}:
        return BuildResult(bundle.report.status, _db_path(config), None, _schema_hash(schema), None, bundle, None, bundle.report)
    build_id = _build_id(schema, bundle.sources)
    inferred_result = run_owlrl(
        bundle.ontology,
        bundle.asserted,
        source_map=bundle.source_map,
        build_id=build_id,
    )
    # Materialize the inferred role separately; never append it to the asserted graph.
    for triple in inferred_result.graph:
        bundle.inferred.add(triple)
    closure_report = ValidationReport(ValidationStatus.PASS, ("closure:not-run",))
    if inferred_result.status == ValidationStatus.PASS:
        from .inference import check_closure_consistency
        closure_report = check_closure_consistency(bundle.ontology, bundle.asserted, bundle.inferred)
    report = _merge_reports(bundle.report, shacl_report, inferred_result.status if hasattr(inferred_result, "status") else None, closure_report)
    if report.status != ValidationStatus.PASS:
        return BuildResult(report.status, _db_path(config), build_id, _schema_hash(schema), None, bundle, inferred_result, report)
    if persist:
        store_result = persist_build(config, bundle, schema, inferred_result, build_id)
        report = _merge_reports(report, ValidationReport(store_result.status, store_result.messages))
        return BuildResult(
            report.status,
            store_result.db_path,
            store_result.build_id,
            store_result.schema_hash,
            store_result.source_hash,
            bundle,
            inferred_result,
            report,
            store_result.quad_count,
        )
    return BuildResult(report.status, _db_path(config), build_id, _schema_hash(schema), None, bundle, inferred_result, report)


def validate_direct(config: Any) -> ValidationReport:
    """Validate Markdown + schema directly without reading persistent SQLite.

    A missing domain ontology schema is a ``NOT_RUN`` stop with ``schema init``
    guidance (exit code 2), never an auto-created empty schema.  Dependency
    absence is checked first so ``DEPENDENCY_MISSING`` keeps its precedence.
    """
    return _evaluate(config, persist=False).report


def _persist_config(config: Any) -> Any:
    """A persisted build must validate every perspective, never one SHACL slice."""
    if not isinstance(config, Mapping):
        return config
    values = dict(config)
    values.pop("perspective", None)
    return values


def build_database(config: Any) -> BuildResult:
    """Validate all five perspectives first, then atomically replace SQLite."""
    requested = config.get("perspective") if isinstance(config, Mapping) else None
    result = _evaluate(_persist_config(config), persist=True)
    messages = ["build.perspective: all"]
    if requested:
        messages.append(f"build.perspective: 忽略请求的单视角切片 {requested}")
    note = ValidationReport(ValidationStatus.PASS, tuple(messages))
    return replace(result, report=_merge_reports(result.report, note))
