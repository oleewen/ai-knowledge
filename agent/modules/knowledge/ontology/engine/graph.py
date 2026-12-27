"""Named-graph assembly for docs-ontology validation and persistence.

The module keeps meta and domain TBox graphs separate from asserted, inferred,
and federation roles.  The asserted graph contains only Markdown facts, the
inferred graph is populated by ``inference.run_owlrl``, and federation contains
read-only projections from ``knowledge-links.yaml``.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import uuid
import copy
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence

import yaml
from rdflib import Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from modules.knowledge.ontology.engine.compose import ComposedSchema
from modules.knowledge.ontology.model.terms import GraphIRI, Section, Source, Term, TermKind, unique_sources
from modules.knowledge.ontology.engine.schema import (
    DomainClass,
    Schema,
    _build_shapes,
    _build_vocabulary,
    apply_perspective,
    axiom_triples,
    build_id as schema_build_id,
    layer_ranks,
    resolve_domain_class,
)
from modules.knowledge.ontology.model.edge_rules import (
    apply_domain_relations,
    apply_reverse_edges,
    edge_allowed,
    entity_kinds,
    normalize_kind,
    relation_inverse,
    relation_specs,
)
from modules.knowledge.ontology.model.source import resolve_source_config, scan_sections

AK = Namespace("https://ai-knowledge.local/ontology#")
SH = Namespace("http://www.w3.org/ns/shacl#")
_REL_LINE = re.compile(r"^\s*-\s*([a-z_]+)\s*:\s*(.*)$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_ENTITY_PREFIX = "urn:ai-knowledge:entity:"


def _normalize_config(config: Any) -> Any:
    if not isinstance(config, Mapping):
        return config
    values = dict(config)
    repo = values.get("repo_root") or values.get("repo")
    if repo is not None:
        values["repo_root"] = Path(repo)
    bundle = values.get("bundle")
    if bundle is not None and "doc_root" not in values and "doc_roots" not in values:
        doc_root = Path(bundle)
        values["doc_root"] = doc_root
        values["knowledge_root"] = doc_root / "knowledge"
    return values


def _data(schema: Any) -> Mapping[str, Any]:
    if isinstance(schema, Schema):
        return schema.data
    if hasattr(schema, "data") and isinstance(schema.data, Mapping):
        return schema.data
    if isinstance(schema, Mapping):
        return schema
    raise TypeError("schema 必须为映射或 Schema")


def _meta_type_for_hierarchy(schema: Any, hierarchy: str) -> str | None:
    data = _data(schema)
    classes = data.get("classes") if isinstance(data, Mapping) else None
    types = classes.get("types") if isinstance(classes, Mapping) else None
    if not isinstance(types, list):
        return None
    for item in types:
        if not isinstance(item, Mapping):
            continue
        matches = item.get("hierarchy") == hierarchy
        levels = item.get("levels")
        if isinstance(levels, list):
            matches = matches or any(
                isinstance(level, Mapping) and f"{item.get('hierarchy')}-L{level.get('level')}" == hierarchy
                for level in levels
            )
        if matches:
            value = item.get("type")
            return value if isinstance(value, str) and value else None
    return None


def _domain_class_triples(schema: Any) -> list[tuple]:
    if not isinstance(schema, ComposedSchema):
        return []
    classes = schema.domain["classes"]
    if not isinstance(classes, Mapping):
        return []
    triples: list[tuple] = []
    for class_id in sorted(classes):
        resolved = resolve_domain_class(schema, str(class_id))
        if resolved is None:
            continue
        domain_class = URIRef(resolved.domain_class)
        meta_class = URIRef(resolved.meta_class)
        triples.append((domain_class, RDF.type, RDFS.Class))
        triples.append((domain_class, RDFS.subClassOf, meta_class))
        label = resolved.label or str(class_id)
        triples.append((domain_class, RDFS.label, Literal(label, lang="zh")))
    return triples


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _relative(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _source_from_file(path: Path, repo_root: Path, *, id: str | None = None, title: str | None = None) -> Source:
    raw = path.read_bytes()
    file_hash = _sha256(raw)
    line_hash = file_hash
    source_hash = _sha256(
        json.dumps(
            {
                "path": _relative(path, repo_root),
                "title_path": title or path.stem,
                "line_start": 1,
                "line_end": max(1, len(raw.splitlines())),
                "id": id,
                "file_hash": file_hash,
                "line_hash": line_hash,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    return Source(
        source_id="src-" + source_hash[:32],
        path=_relative(path, repo_root),
        title_path=title or path.stem,
        line_start=1,
        line_end=max(1, len(raw.splitlines())),
        file_hash=file_hash,
        line_hash=line_hash,
        source_hash=source_hash,
        id=id,
    )


def schema_source(schema: Any, repo_root: Path | None = None) -> Source:
    """Return the synthetic source row used by TBox triples."""
    path = Path(getattr(schema, "path", Path("agent/modules/knowledge/ontology/model/schemas/schema.json")))
    if not path.is_file():
        payload = _sha256(json.dumps(_data(schema), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        return Source(
            source_id="src-" + payload[:32],
            path="schema.json",
            title_path="ontology schema",
            line_start=1,
            line_end=1,
            file_hash=payload,
            line_hash=payload,
            source_hash=payload,
        )
    if repo_root is None:
        try:
            root = path.resolve().parents[3]
        except IndexError:
            root = Path.cwd()
    else:
        root = Path(repo_root)
    return _source_from_file(path, root, title="ontology schema")


def behavior_iri(behavior_id: str, namespace: str | None = None) -> URIRef:
    """Return the stable TBox IRI for one behavior declaration."""
    base = str(namespace) if namespace else str(AK)
    return URIRef(f"{base}behavior/{behavior_id}")


def _behavior_triples(
    data: Mapping[str, Any],
    *,
    namespace: str | None = None,
    class_iri: Any = None,
) -> list[tuple]:
    """Project ``behaviors`` declarations into TBox triples.

    Behavior metadata is TBox only: it never enters ``asserted`` and never adds
    a sixth graph.  Owner class and transition endpoints become class/state IRIs;
    unresolved reference IDs stay literals so no unregistered class is implied.
    """
    behaviors = data.get("behaviors")
    if not isinstance(behaviors, Mapping) or not behaviors:
        return []
    namespace = namespace or str(data["namespace"]["ontology"])
    ak = AK
    triples: list[tuple] = [
        (ak.Behavior, RDF.type, RDFS.Class),
        (ak.BehaviorState, RDF.type, RDFS.Class),
        (ak.BehaviorTransition, RDF.type, RDFS.Class),
    ]
    for behavior_id, spec in sorted(behaviors.items(), key=lambda item: str(item[0])):
        if not isinstance(spec, Mapping):
            raise ValueError(f"behaviors.{behavior_id} must be an object")
        missing = [key for key in ("label", "owner_class", "kind")
                   if not isinstance(spec.get(key), str) or not spec.get(key)]
        if missing:
            raise ValueError(f"behaviors.{behavior_id} missing required property: {', '.join(missing)}")
        node = behavior_iri(str(behavior_id), namespace)
        triples.extend([
            (node, RDF.type, ak.Behavior),
            (node, ak.behaviorId, Literal(str(behavior_id))),
            (node, ak.ownerClass, class_iri(str(spec["owner_class"])) if class_iri else ak[str(spec["owner_class"])]),
            (node, ak.kind, Literal(str(spec["kind"]))),
            (node, RDFS.label, Literal(str(spec["label"]), lang="zh")),
        ])
        for key, predicate in (
            ("inputs", ak.input),
            ("outputs", ak.output),
            ("preconditions", ak.precondition),
            ("effects", ak.effect),
        ):
            for value in spec.get(key) or ():
                triples.append((node, predicate, Literal(str(value))))
        for key, predicate in (("process", ak.process), ("realizes", ak.realizes), ("source", ak.source)):
            value = spec.get(key)
            if value is not None:
                triples.append((node, predicate, Literal(str(value))))

        states = spec.get("states") or {}
        if not isinstance(states, Mapping):
            raise ValueError(f"behaviors.{behavior_id}.states must be an object")
        if states:
            for state_id, state in sorted(states.items(), key=lambda item: str(item[0])):
                if not isinstance(state, Mapping):
                    raise ValueError(f"behaviors.{behavior_id}.states.{state_id} must be an object")
                state_node = URIRef(f"{node}/state/{state_id}")
                triples.extend([
                    (node, ak.state, state_node),
                    (state_node, RDF.type, ak.BehaviorState),
                    (state_node, ak.stateId, Literal(str(state_id))),
                    (state_node, RDFS.label, Literal(str(state.get("label", state_id)), lang="zh")),
                ])
                for key, predicate in (("initial", ak.initial), ("final", ak.final)):
                    if key in state:
                        triples.append((state_node, predicate, Literal(bool(state[key]))))
                for value in state.get("invariants") or ():
                    triples.append((state_node, ak.invariant, Literal(str(value))))

        transitions = spec.get("transitions") or {}
        if not isinstance(transitions, Mapping):
            raise ValueError(f"behaviors.{behavior_id}.transitions must be an object")
        if transitions:
            for transition_id, transition in sorted(transitions.items(), key=lambda item: str(item[0])):
                if not isinstance(transition, Mapping):
                    raise ValueError(f"behaviors.{behavior_id}.transitions.{transition_id} must be an object")
                for key in ("from", "to"):
                    value = transition.get(key)
                    if not isinstance(value, str) or not value:
                        raise ValueError(
                            f"behaviors.{behavior_id}.transitions.{transition_id} missing required property {key}"
                        )
                    if value not in states:
                        raise ValueError(
                            f"behaviors.{behavior_id}.transitions.{transition_id}.{key} references unknown state: {value}"
                        )
                transition_node = URIRef(f"{node}/transition/{transition_id}")
                triples.extend([
                    (node, ak.transition, transition_node),
                    (transition_node, RDF.type, ak.BehaviorTransition),
                    (transition_node, ak.transitionId, Literal(str(transition_id))),
                    (transition_node, ak["from"], URIRef(f"{node}/state/{transition['from']}")),
                    (transition_node, ak.to, URIRef(f"{node}/state/{transition['to']}")),
                ])
                event = transition.get("event")
                if event is not None:
                    triples.append((transition_node, ak.event, Literal(str(event))))
                for key, predicate in (("guard", ak.guard), ("effects", ak.effect), ("rules", ak.rule)):
                    for value in transition.get(key) or ():
                        triples.append((transition_node, predicate, Literal(str(value))))
    return triples


def entity_iri(schema: Any, id: str) -> URIRef:
    """Build the stable entity IRI from ``schema.namespace.uuid5_namespace``."""
    data = _data(schema)
    namespace = uuid.UUID(str(data["namespace"]["uuid5_namespace"]))
    return URIRef(_ENTITY_PREFIX + str(uuid.uuid5(namespace, str(id))))


def _merge_source(mapping: dict, triple: tuple, source: Source) -> None:
    existing = mapping.get(triple, ())
    mapping[triple] = unique_sources((*existing, source))


def _normalize_kind(value: Any) -> str:
    return normalize_kind(value)


def _entity_kinds(entity: Mapping[str, Any]) -> tuple[str, ...]:
    """Kinds an entity can match: meta hierarchy and domain class id (if any).

    Domain entities carry the meta hierarchy in ``hierarchy`` and the domain
    class id in ``type``; domain relation edges are declared with the domain
    class ids, so both forms must be considered.  The semantics live in the
    shared contract so the unified validator cannot drift from this module.
    """
    return entity_kinds(entity.get("hierarchy", ""), entity.get("type"))


def _allowed_for(verb: str, rules_allowed: Mapping[str, set], source: Mapping[str, Any],
                 target: Mapping[str, Any]) -> bool:
    return edge_allowed(rules_allowed.get(verb, set()),
                        _entity_kinds(source), _entity_kinds(target))


def _kind_from_id(id: str) -> str:
    leaf = str(id).rsplit("/", 1)[-1]
    if leaf.startswith("BSD-L"):
        match = re.match(r"BSD-L(\d+)", leaf)
        if match:
            return "BSD" + match.group(1)
    return leaf.split("-", 1)[0]


def _relation_rules(schema: Any) -> tuple[dict, dict, set, set]:
    data = _data(schema)
    relations = data.get("relations", {})
    forward = {}
    for verb, values in relations.get("allowed_edges", {}).items():
        edges = set()
        for value in values:
            if "→" not in str(value):
                continue
            source, target = str(value).split("→", 1)
            edges.add((_normalize_kind(source), _normalize_kind(target)))
        forward[verb] = edges
    # Schema v2 replaced properties.verbs with properties.relations; the shared
    # contract reads both shapes and registers the reverse verb in both
    # directions, so a reverse verb also requires its forward counterpart.
    specs = relation_specs(data.get("properties", {}) or {})
    inverse = relation_inverse(specs)

    allowed = {verb: set(edges) for verb, edges in forward.items()}
    apply_reverse_edges(allowed, forward, specs)

    # Domain-declared relations (not in the meta allowed_edges table) carry
    # their endpoint classes on the declaration; the shared contract derives
    # the allowed edge from them so domain entities can use the verb.  Domain
    # classes are compared by entity `type` (see `_entity_kinds`), not by
    # hierarchy.
    apply_domain_relations(allowed, inverse, specs)
    for edge in relations.get("forbidden_edges", []):
        verb = edge.get("verb")
        if verb in allowed:
            allowed[verb].discard((_normalize_kind(edge["source"]), _normalize_kind(edge["target"])))
    cross_back = {
        (_normalize_kind(item["source"]), item["verb"], _normalize_kind(item["target"]))
        for item in relations.get("cross_layer_backwrite", [])
    }
    cross_one = {
        (_normalize_kind(item["source"]), item["verb"], _normalize_kind(item["target"]))
        for item in relations.get("cross_layer_oneside", [])
    }
    return allowed, inverse, cross_back, cross_one


def _extract_targets(value: str) -> list[str]:
    targets: list[str] = []
    for token in re.split(r"[,\s]+", value.strip()):
        token = token.strip()
        if not token:
            continue
        match = _LINK.search(token)
        target = match.group(1) if match else token
        targets.append(target)
    return targets


def _relation_records(section: Section) -> list[tuple[str, str, int]]:
    records: list[tuple[str, str, int]] = []
    in_body = False
    current_verb: Optional[str] = None
    for offset, raw in enumerate(section.body.splitlines()):
        stripped = raw.strip()
        if raw.startswith("## "):
            in_body = stripped in ("## 关系", "## 跨视角")
            current_verb = None
            continue
        if not in_body:
            continue
        match = _REL_LINE.match(raw)
        if match:
            current_verb = match.group(1)
            rest = match.group(2).strip()
            if rest:
                for target in _extract_targets(rest):
                    records.append((current_verb, target, section.line_start + offset))
            continue
        if current_verb and stripped.startswith("- "):
            for target in _extract_targets(stripped[2:]):
                records.append((current_verb, target, section.line_start + offset))
    return records


def _frontmatter(path: Path) -> Mapping[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    if not text.startswith("---"):
        return None
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not match:
        return None
    try:
        value = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return None
    return value if isinstance(value, Mapping) else None


def _profile_values(metadata: Mapping[str, Any]) -> Mapping[str, Any] | None:
    value = metadata.get("ontology")
    if not isinstance(value, Mapping):
        return None
    return value


def _discover_sections(config: Any) -> list[Section]:
    config = _normalize_config(config)
    if isinstance(config, Mapping) and config.get("sources") is not None:
        return _sections_from_sources(config["sources"], config)
    if isinstance(config, Mapping) and config.get("doc_roots"):
        output: list[Section] = []
        repo = Path(config.get("repo_root", Path.cwd())).resolve()
        for doc_root in config["doc_roots"]:
            doc = Path(doc_root)
            if not doc.is_absolute():
                doc = repo / doc
            output.extend(scan_sections({
                "repo_root": repo,
                "doc_root": doc,
                "knowledge_root": doc / "knowledge",
            }))
        return sorted(output, key=lambda item: (item.path, item.line_start, item.line_end, item.source_id))
    return scan_sections(config)


def _sections_from_sources(sources: Iterable[Any], config: Any) -> list[Section]:
    config = _normalize_config(config)
    repo = Path((config or {}).get("repo_root", Path.cwd())).resolve()
    output: list[Section] = []
    for item in sources:
        if isinstance(item, Section):
            output.append(item)
        elif isinstance(item, Source):
            path = Path(item.path)
            if not path.is_absolute():
                path = repo / path
            if path.is_file():
                output.extend(scan_sections({
                    "repo_root": repo,
                    "doc_root": path.parent,
                    "knowledge_root": path.parent,
                }))
        elif isinstance(item, (str, Path)):
            path = Path(item)
            if not path.is_absolute():
                path = repo / path
            if path.is_file():
                output.extend(scan_sections({
                    "repo_root": repo,
                    "doc_root": path.parent,
                    "knowledge_root": path.parent,
                }))
    return sorted(output, key=lambda item: (item.path, item.line_start, item.line_end, item.source_id))


@dataclass
class GraphBundle:
    """Five named graphs plus deterministic source/premise metadata."""

    dataset: Dataset
    sources: tuple[Source, ...] = ()
    source_map: Mapping[tuple, tuple[Source, ...]] | None = None
    entities: Mapping[str, Mapping[str, Any]] | None = None
    report: Any = None
    federation_report: Any = None
    shapes: Graph | None = None
    perspective: str | None = None
    schema: Any = None

    def __post_init__(self) -> None:
        self.source_map = dict(self.source_map or {})
        self.entities = dict(self.entities or {})

    @property
    def meta(self) -> Graph:
        return self.dataset.graph(GraphIRI.META.value)

    @property
    def domain(self) -> Graph:
        return self.dataset.graph(GraphIRI.DOMAIN.value)

    @property
    def ontology(self) -> Graph:
        """Read-only compatibility union of the meta and domain TBox graphs."""
        return self.dataset.graph(GraphIRI.META.value) + self.dataset.graph(GraphIRI.DOMAIN.value)

    @property
    def asserted(self) -> Graph:
        return self.dataset.graph(GraphIRI.ASSERTED.value)

    @property
    def inferred(self) -> Graph:
        return self.dataset.graph(GraphIRI.INFERRED.value)

    @property
    def federation(self) -> Graph:
        return self.dataset.graph(GraphIRI.FEDERATION.value)

    # Explicit aliases make the graph roles clear at call sites and in tests.
    meta_graph = meta
    domain_graph = domain
    ontology_graph = ontology
    asserted_graph = asserted
    inferred_graph = inferred
    federation_graph = federation

    def sources_for(self, triple: tuple) -> tuple[Source, ...]:
        return tuple(self.source_map.get(triple, ()))


def _report(values: Sequence[tuple[Any, str]]) -> Any:
    from modules.knowledge.ontology.model.status import ValidationReport, aggregate_status
    statuses = [value[0] for value in values]
    return ValidationReport(aggregate_status(statuses), tuple(value[1] for value in values))


def _add_ontology(bundle: GraphBundle, schema: Any) -> None:
    ontology = bundle.meta
    domain_graph = bundle.domain
    meta_data = schema.meta.data if isinstance(schema, ComposedSchema) else _data(schema)
    shapes = _build_shapes(meta_data)
    vocabulary = _build_vocabulary(meta_data)
    for triple in tuple(vocabulary):
        ontology.add(triple)
    for triple in tuple(shapes):
        ontology.add(triple)
    bundle.shapes = shapes
    src = schema_source(schema)
    data = _data(schema)
    for triple in _behavior_triples(meta_data):
        ontology.add(triple)
    build = data.get("build", {}) if isinstance(data.get("build", {}), Mapping) else {}
    generator_version = str(build.get("generator_version", "unknown"))
    build_id = schema_build_id(schema, src.file_hash)
    metadata_triples = (
        (AK.Ontology, AK.sourceHash, Literal(src.file_hash)),
        (AK.Ontology, AK.buildId, Literal(build_id)),
        (AK.Ontology, AK.generatorVersion, Literal(generator_version)),
    )
    for triple in tuple(ontology) + metadata_triples:
        if triple not in ontology:
            ontology.add(triple)
        _merge_source(bundle.source_map, triple, src)
    if isinstance(schema, ComposedSchema):
        domain_src = schema_source(schema.domain)
        for triple in _domain_class_triples(schema):
            domain_graph.add(triple)
            _merge_source(bundle.source_map, triple, domain_src)
        domain_data = dict(schema.domain.data)
        domain_namespace = str(schema.namespaces["domain"])
        domain_data["namespace"] = {"ontology": domain_namespace}

        def domain_class_iri(class_id: str) -> URIRef:
            resolved = resolve_domain_class(schema, class_id)
            return URIRef(resolved.domain_class if resolved is not None else f"{domain_namespace}{class_id}")

        domain_triples = list(_behavior_triples(
            domain_data,
            namespace=domain_namespace,
            class_iri=domain_class_iri,
        ))
        domain_triples.extend(axiom_triples(domain_data, scope="domain"))
        for triple in domain_triples:
            domain_graph.add(triple)
            _merge_source(bundle.source_map, triple, domain_src)


def _parse_docsconfig(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return values
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _sep, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _workspace_for(config: Any, repo: Path, doc_roots: Sequence[Any]) -> Path | None:
    """Resolve WORK_SPACE from the repository's own .docsconfig and agent configs.

    Mirrors the shared Foundation resolver without executing shell code and
    without reading the development tree: discovers the nearest ``.docsconfig``, reads
    ``AGENT_ROOT`` / ``AGENT_DIR``, loads ``{agent}/configs`` ``WORK_SPACE`` and
    verifies the configured repository owner matches the config location.
    """
    if isinstance(config, Mapping):
        explicit = config.get("workspace") or config.get("work_space")
        if explicit:
            return Path(explicit).expanduser().resolve()
    root = Path(repo).resolve()
    cfg = next((p / ".docsconfig" for p in (root, *root.parents) if (p / ".docsconfig").is_file()), None)
    if cfg is None:
        return None
    values = _parse_docsconfig(cfg)
    repo_dir = values.get("REPO_DIR", "")
    doc_dir = values.get("DOC_DIR", "")
    agent_root = values.get("AGENT_ROOT", "")
    agent_dir = values.get("AGENT_DIR", "")
    if not repo_dir or not doc_dir or not agent_root or not agent_dir:
        return None
    if Path(agent_dir).is_absolute() or ".." in Path(agent_dir).parts or agent_dir in {".", ""}:
        return None
    kind = values.get("KNOWLEDGE_TYPE", "")
    if kind and kind not in {"application", "system", "business", "enterprise", "meta"}:
        return None
    configs = Path(agent_root).expanduser() / agent_dir / "configs"
    try:
        lines = configs.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None
    raw = ""
    for line in lines:
        if line.startswith("WORK_SPACE="):
            raw = line.split("=", 1)[1].strip().strip('"').strip("'")
            break
    if not raw:
        return None
    workspace = Path(raw).expanduser().resolve()
    if (workspace / repo_dir).resolve() != cfg.parent.resolve():
        return None
    return workspace


def _federation_local_target(workspace: Path | None, raw_path: str, dir_value: str) -> tuple[str, str]:
    """Return (status, message) for one local federation target."""
    prefix = "${WORK_SPACE}"
    if not raw_path:
        return "UNVERIFIED", "federation.external: 空 path 不可读"
    if workspace is None:
        return "UNVERIFIED", f"federation.workspace_missing: {raw_path}"
    if raw_path != prefix and not raw_path.startswith(prefix + "/"):
        return "UNVERIFIED", f"federation.external: {raw_path} 不可读"
    relative = raw_path[len(prefix):].lstrip("/")
    relative_path = Path(relative) if relative else Path(".")
    dir_path = Path(dir_value) if dir_value else Path(".")
    if relative_path.is_absolute() or ".." in relative_path.parts:
        return "FAIL", f"federation.path_traversal: {raw_path}"
    if dir_path.is_absolute() or ".." in dir_path.parts:
        return "FAIL", f"federation.dir_traversal: {dir_value}"
    try:
        workspace = workspace.resolve()
        target = (workspace / relative_path / dir_path).resolve()
    except (OSError, RuntimeError):
        return "UNVERIFIED", f"federation.unreadable: {raw_path}"
    if target != workspace and workspace not in target.parents:
        return "FAIL", f"federation.path_traversal: {raw_path}"
    current = workspace
    try:
        for part in (*relative_path.parts, *dir_path.parts):
            if part in ("", "."):
                continue
            current = current / part
            if current.is_symlink():
                return "UNVERIFIED", f"federation.symlink: {raw_path}"
    except (OSError, RuntimeError):
        return "UNVERIFIED", f"federation.unreadable: {raw_path}"
    try:
        if not target.exists():
            return "FAIL", f"federation.missing: {raw_path} 本地目标不存在"
        if not target.is_dir():
            return "FAIL", f"federation.not_directory: {raw_path}"
    except (OSError, RuntimeError):
        return "UNVERIFIED", f"federation.unreadable: {raw_path}"
    if not os.access(target, os.R_OK | os.X_OK):
        return "UNVERIFIED", f"federation.unreadable: {raw_path}"
    return "PASS", f"federation.path: {raw_path}"


def _build_federation(bundle: GraphBundle, config: Any) -> Any:
    from modules.knowledge.ontology.model.status import ValidationStatus
    messages: list[tuple[Any, str]] = []
    repo = Path((config or {}).get("repo_root", Path.cwd())).resolve()
    doc_roots = (config or {}).get("doc_roots") or []
    if not doc_roots and (config or {}).get("doc_root"):
        doc_roots = [(config or {}).get("doc_root")]
    if not doc_roots:
        doc_roots = [repo / layer for layer in layer_ranks(bundle.schema)]
    workspace = _workspace_for(config, repo, doc_roots)
    seen_entity_ids: set[str] = set()
    found = False
    for doc_root in doc_roots:
        path = Path(doc_root)
        if not path.is_absolute():
            path = repo / path
        links_path = path / "knowledge-links.yaml"
        if not links_path.is_file():
            continue
        found = True
        try:
            payload = yaml.safe_load(links_path.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            messages.append((ValidationStatus.UNVERIFIED, f"federation.unreadable: {exc}"))
            continue
        entries = payload.get("links", []) if isinstance(payload, Mapping) else []
        if not isinstance(entries, list):
            messages.append((ValidationStatus.FAIL, "federation.invalid: links 必须为数组"))
            continue
        src = _source_from_file(links_path, repo, title="knowledge-links")
        for entry in entries:
            if not isinstance(entry, Mapping) or entry.get("type") not in {"parent", "child", "meta", "dependency"}:
                messages.append((ValidationStatus.FAIL, "federation.invalid: 条目 type 非法"))
                continue
            serialized = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            link_iri = URIRef("urn:ai-knowledge:federation-link:" + _sha256(serialized.encode("utf-8"))[:32])
            triples = [
                (link_iri, RDF.type, AK.FederationLink),
                (link_iri, AK.linkType, Literal(str(entry["type"]))),
            ]
            for predicate, key in (
                (AK.repository, "repository"),
                (AK.path, "path"),
                (AK.dir, "dir"),
                (AK.name, "name"),
            ):
                value = str(entry.get(key, "")).strip()
                if value:
                    triples.append((link_iri, predicate, Literal(value)))
            if entry.get("target_layer"):
                triples.append((link_iri, AK.targetLayer, Literal(str(entry["target_layer"]))))
            for triple in triples:
                bundle.federation.add(triple)
                _merge_source(bundle.source_map, triple, src)
            # meta is the installation source registry, not an entity federation
            # target.  Keep its projection, but do not make local validation
            # UNVERIFIED merely because the remote source is not checked out.
            if entry.get("type") == "meta":
                continue
            for entity_id in entry.get("entity_ids", []) if entry.get("type") == "dependency" else []:
                entity_id = str(entity_id)
                if entity_id in seen_entity_ids:
                    messages.append((ValidationStatus.FAIL, f"federation.ambiguous: {entity_id}"))
                seen_entity_ids.add(entity_id)
                entity_iri_value = entity_iri(bundle.schema, entity_id)
                triple = (entity_iri_value, AK.federationDependency, link_iri)
                bundle.federation.add(triple)
                _merge_source(bundle.source_map, triple, src)

            status, message = _federation_local_target(
                workspace,
                str(entry.get("path", "")),
                str(entry.get("dir", "")),
            )
            messages.append((ValidationStatus[status], message))
    if not found or not messages:
        return _report([(ValidationStatus.NOT_APPLICABLE, "federation.none: 未登记适用 knowledge-links")])
    return _report(messages)


def _entity_metadata(
    bundle: GraphBundle,
    schema: Any,
    id: str,
    metadata: Mapping[str, Any],
    source: Source,
    domain_class: DomainClass | None = None,
) -> None:
    asserted = bundle.asserted
    node = entity_iri(schema, id)
    fields = metadata
    hierarchy = str(fields["hierarchy"])
    triples = [
        (node, RDF.type, AK.Entity),
        (node, AK.type, Literal(str(fields["type"]))),
        (node, AK.id, Literal(id)),
        (node, AK.title, Literal(str(fields["title"]))),
        (node, AK.description, Literal(str(fields["description"]))),
        (node, AK.timestamp, Literal(str(fields["timestamp"]))),
    ]
    if domain_class is None:
        meta_class = AK[hierarchy]
        triples.extend([
            (node, RDF.type, meta_class),
            (node, AK.metaClass, meta_class),
            (node, AK.hierarchy, Literal(hierarchy)),
        ])
    else:
        triples.extend([
            (node, RDF.type, URIRef(domain_class.domain_class)),
            (node, RDF.type, URIRef(domain_class.meta_class)),
            (node, AK.domainClass, URIRef(domain_class.domain_class)),
            (node, AK.metaClass, URIRef(domain_class.meta_class)),
            (node, AK.hierarchy, Literal(domain_class.hierarchy)),
        ])
    perspective = fields.get("perspective")
    if perspective:
        triples.append((node, AK.perspective, AK[str(perspective).capitalize() + "Perspective"]))
    layer = fields.get("layer_scope")
    ranks = layer_ranks(schema)
    if layer in ranks:
        triples.append((node, AK.layerRank, Literal(ranks[layer], datatype=XSD.integer)))
    if hierarchy.startswith("BSD-L"):
        triples.append((node, AK.level, Literal(int(hierarchy.rsplit("L", 1)[-1]), datatype=XSD.integer)))
    for tag in fields.get("tags", []) or []:
        triples.append((node, AK.tags, Literal(str(tag))))
    for triple in triples:
        asserted.add(triple)
        _merge_source(bundle.source_map, triple, source)


def _layer_for_path(path: Path, config: Any) -> str | None:
    """Resolve the configured logical layer for one entity path."""
    if not isinstance(config, Mapping):
        return None
    roots = list(config.get("doc_roots") or [])
    if not roots and config.get("doc_root"):
        roots = [config["doc_root"]]
    repo = Path(config.get("repo_root", Path.cwd())).resolve()
    resolved = Path(path).resolve()
    for item in roots:
        doc = Path(item)
        if not doc.is_absolute():
            doc = repo / doc
        doc = doc.resolve()
        if doc != resolved and doc not in resolved.parents:
            continue
        cfg = next((p / ".docsconfig" for p in (doc, *doc.parents) if (p / ".docsconfig").is_file()), None)
        if cfg is not None:
            kind = _parse_docsconfig(cfg).get("KNOWLEDGE_TYPE", "")
            if kind in {"enterprise", "business", "system", "application"}:
                return str(kind)
        if doc.name in {"enterprise", "business", "system", "application"}:
            return doc.name
    return None


def _build_asserted(bundle: GraphBundle, schema: Any, sections: Sequence[Section], config: Any) -> tuple[Any, dict[str, Any]]:
    rules_allowed, inverse, cross_back, cross_one = _relation_rules(schema)
    ranks = layer_ranks(schema)
    from modules.knowledge.ontology.model.status import ValidationStatus

    by_path: dict[str, list[Section]] = defaultdict(list)
    for section in sections:
        by_path[section.path].append(section)
    repo = Path((config or {}).get("repo_root", Path.cwd())).resolve()
    entities: dict[str, Mapping[str, Any]] = {}
    entity_paths: dict[str, Path] = {}
    entity_bodies: dict[str, str] = {}
    relation_edges: list[tuple[str, str, str, Source]] = []
    messages: list[tuple[Any, str]] = []
    legacy_ids: set[str] = set()
    by_local: dict[str, list[str]] = defaultdict(list)

    for relative, path_sections in sorted(by_path.items()):
        path = Path(relative)
        if not path.is_absolute():
            path = repo / path
        if not path.is_file():
            continue
        if (config or {}).get("skip_examples") and "EXAMPLE" in path.as_posix():
            continue
        if "chapters" in path.parts or "overview" in path.parts:
            continue
        metadata = _frontmatter(path)
        if metadata is None:
            if "knowledge" in path.parts:
                messages.append((ValidationStatus.FAIL, f"markdown.frontmatter: {path} 无法解析"))
            continue
        nested_fields = _profile_values(metadata)
        fields = nested_fields
        if fields is None and metadata.get("id") and metadata.get("hierarchy"):
            fields = metadata
        if fields is None:
            continue
        # PyYAML may turn an unquoted ISO timestamp into datetime; Profile v2
        # remains a string contract, so normalize only the graph ingestion view.
        normalized_metadata = dict(metadata)
        normalized_fields = dict(fields)
        if hasattr(normalized_fields.get("timestamp"), "isoformat"):
            normalized_fields["timestamp"] = normalized_fields["timestamp"].isoformat()
        if nested_fields is not None:
            normalized_metadata["ontology"] = normalized_fields
        metadata = normalized_metadata
        fields = normalized_fields
        domain_class = None
        parse_metadata = metadata
        if isinstance(schema, ComposedSchema):
            type_id = str(fields.get("type") or "")
            hierarchy = str(fields.get("hierarchy") or "")
            domain_class = resolve_domain_class(schema, type_id)
            if domain_class is not None:
                if hierarchy != domain_class.hierarchy:
                    messages.append((
                        ValidationStatus.FAIL,
                        f"domain.hierarchy: {type_id} requires {domain_class.hierarchy}, got {hierarchy}",
                    ))
                    continue
                meta_type = _meta_type_for_hierarchy(schema, domain_class.hierarchy)
                if meta_type is None:
                    messages.append((
                        ValidationStatus.FAIL,
                        f"domain.hierarchy: {domain_class.hierarchy} has no registered meta type",
                    ))
                    continue
                parse_metadata = copy.deepcopy(metadata)
                parse_fields = _profile_values(parse_metadata)
                if parse_fields is not None:
                    parse_fields["type"] = meta_type
                else:
                    parse_metadata["type"] = meta_type
        try:
            from modules.knowledge.ontology.model.profile import OntologyProfile, parse_ontology_profile
            profile = parse_ontology_profile(parse_metadata, allow_legacy=True)
            if profile.model_version == 'v1':
                legacy_ids.update((profile.id, profile.id.rsplit('/', 1)[-1]))
                messages.append((ValidationStatus.UNVERIFIED, f"markdown.migration: {path}: {profile.migration_notice}"))
                continue
            from modules.knowledge.federation.identity_contract import validate_declaration
            validate_declaration(path, fields)
            from modules.knowledge.federation.capability_extensions import validate_extensions
            validate_extensions(path, fields)
            id = profile.id
            values = dict(fields)
            values.update({
                "id": profile.id,
                "type": profile.type,
                "title": profile.title,
                "description": profile.description,
                "timestamp": profile.timestamp,
                "hierarchy": profile.hierarchy,
                "perspective": profile.perspective,
                "layer_scope": profile.layer_scope,
                "tags": profile.tags,
            })
            if domain_class is not None:
                values["type"] = domain_class.class_id
        except Exception as exc:
            messages.append((ValidationStatus.FAIL, f"markdown.profile: {path}: {exc}"))
            continue
        # A knowledge entity must be authored in the layer declared by its
        # hierarchy; a profile claiming a different first-definition layer is
        # rejected by the unified validator too (three-path consistency).
        expected_layer = _layer_for_path(path, config)
        if expected_layer and profile.layer_scope and profile.layer_scope != expected_layer:
            messages.append((ValidationStatus.FAIL,
                             f"markdown.profile: {path}: 实体首次定义层应为 {profile.layer_scope}，当前为 {expected_layer}"))
            continue
        if id in entities:
            messages.append((
                ValidationStatus.FAIL,
                f"markdown.duplicate_full_id: {id} at {path} (already {entity_paths[id]})",
            ))
            continue
        source = path_sections[0].as_source() if path_sections else _source_from_file(path, repo)
        entities[id] = values
        entity_paths[id] = path
        entity_bodies[id] = "\n".join(section.body for section in path_sections)
        by_local[id.rsplit("/", 1)[-1]].append(id)
        _entity_metadata(bundle, schema, id, values, source, domain_class)
        for section in path_sections:
            for verb, target, line_number in _relation_records(section):
                relation_source = next(
                    (item.as_source() for item in path_sections if item.line_start <= line_number <= item.line_end),
                    source,
                )
                relation_edges.append((id, verb, target, relation_source))
        messages.append((ValidationStatus.PASS, f"markdown.profile: {path}"))

    def resolve(target: str) -> tuple[Optional[str], Optional[str]]:
        if target in legacy_ids:
            return None, f"v1 只读目标，迁移前禁止引用: {target}"
        if "/" in target:
            if target in entities:
                return target, None
            return None, f"目标不存在: {target}"
        candidates = by_local.get(target, [])
        if len(candidates) == 1:
            return candidates[0], None
        if len(candidates) > 1:
            return None, f"目标不唯一: {target} ({', '.join(sorted(candidates))})"
        return None, f"目标不存在: {target}"

    def outside_parent_scope(source_id, verb, target):
        # Standalone validation cannot prove an upstream owner is absent.
        kind = entities[source_id]["hierarchy"]
        upstream = {("PL", "parent"): "BS", ("PD", "parent"): "PL",
                    ("DD", "maps_to"): "BO"}.get((kind, verb))
        if not upstream or not target.startswith(upstream + "-"):
            return False
        if any(row["hierarchy"] == upstream for row in entities.values()):
            return False
        for parent in entity_paths[source_id].parents:
            if parent.name != "knowledge":
                continue
            links = parent.parent / "knowledge-links.yaml"
            if not links.is_file():
                return False
            try:
                data = yaml.safe_load(links.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError):
                return False
            entries = data.get("links") if isinstance(data, Mapping) else None
            return isinstance(entries, list) and any(
                isinstance(entry, Mapping) and entry.get("type") == "parent" for entry in entries)
        return False

    reverse_pairs: set[tuple[str, str, str]] = set()
    for source_id, verb, target, _source in relation_edges:
        resolved, error = resolve(target)
        if resolved is None:
            if outside_parent_scope(source_id, verb, target):
                messages.append((ValidationStatus.UNVERIFIED,
                                 f"relations.target: {source_id}.{verb} -> {target}: 上游主定义未纳入校验范围"))
            else:
                messages.append((ValidationStatus.FAIL, f"relations.target: {source_id}.{verb} -> {target}: {error}"))
            continue
        source_kind = _normalize_kind(entities[source_id]["hierarchy"])
        target_kind = _normalize_kind(entities[resolved]["hierarchy"])
        reverse_pairs.add((source_id, verb, resolved))
        source_iri = entity_iri(schema, source_id)
        target_iri = entity_iri(schema, resolved)
        triple = (source_iri, AK[verb], target_iri)
        bundle.asserted.add(triple)
        _merge_source(bundle.source_map, triple, _source)
        if verb not in rules_allowed:
            messages.append((ValidationStatus.FAIL, f"relations.verb: 未知或退役关系字段 {verb}"))
            continue
        if not _allowed_for(verb, rules_allowed, entities[source_id], entities[resolved]):
            messages.append((ValidationStatus.FAIL, f"relations.allowed: 不允许 {source_kind}.{verb} -> {target_kind}"))
            continue
        messages.append((ValidationStatus.PASS, f"relations.allowed: {verb} -> {resolved}"))
        source_layer = entities[source_id].get("layer_scope")
        target_layer = entities[resolved].get("layer_scope")
        if source_layer == target_layer:
            # The reverse edge is checked after all declarations are indexed.
            continue
        if (source_kind, verb, target_kind) in cross_back:
            messages.append((ValidationStatus.FAIL, f"relations.cross_layer_backwrite: 不允许回写 {source_kind}.{verb} -> {target_kind}"))
        else:
            source_rank = ranks.get(source_layer)
            target_rank = ranks.get(target_layer)
            # Cross-layer facts are authored at the lower endpoint.  PD.uses_to
            # SYS is a consumption exception in the machine schema.
            upper_exception = (source_kind, verb, target_kind) in cross_one
            if source_rank is not None and target_rank is not None and source_rank <= target_rank and not upper_exception:
                messages.append((ValidationStatus.FAIL, f"relations.cross_layer_direction: 上层不得声明 {source_kind}.{verb} -> {target_kind}"))
            else:
                messages.append((ValidationStatus.LAYER_CROSS, f"relations.reverse: 跨层单向关系 {verb} -> {resolved}"))

    # Technology runtime evidence and credential safety use the shared schema-driven contract.
    from modules.knowledge.ontology.model import edge_rules as shared_edge_rules
    schema_data = _data(schema)
    capability_context = {key: {**value, "path": entity_paths[key], "edges": []} for key, value in entities.items()}
    for source, verb, target, _ in relation_edges:
        capability_context[source]["edges"].append((verb, target))
    capability_context.update({leaf: capability_context[ids[0]]
                               for leaf, ids in by_local.items() if len(ids) == 1})
    for entity_id, values in sorted(entities.items()):
        body = entity_bodies.get(entity_id, "")
        for status_name, rule, evidence in shared_edge_rules.technology_findings(values, body, schema_data):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        entity_edges = [(verb, target) for source, verb, target, _src in relation_edges if source == entity_id]
        related = dict(entities)
        related.update({leaf: entities[ids[0]] for leaf, ids in by_local.items() if len(ids) == 1})
        for status_name, rule, evidence in shared_edge_rules.business_capability_findings(capability_context[entity_id], schema_data, capability_context):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.domain_model_findings({**values, "edges": entity_edges}, schema_data, related):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.process_model_findings({**values, "edges": entity_edges}, schema_data, related):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.product_coverage_findings(capability_context[entity_id], schema_data, capability_context):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.data_lineage_findings(capability_context[entity_id], schema_data, capability_context):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.product_behavior_findings({**values, "edges": entity_edges}, schema_data, related):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.entrypoint_findings({**capability_context[entity_id], "body": body}, schema_data, capability_context):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))
        for status_name, rule, evidence in shared_edge_rules.service_capability_findings(capability_context[entity_id], schema_data, capability_context):
            messages.append((getattr(ValidationStatus, status_name), f"{rule}: {entity_id}: {evidence}"))

    # Same-layer bilateral contract, except the explicit cross-layer single-side set.
    for source_id, verb, target, _source in relation_edges:
        resolved, _error = resolve(target)
        if resolved is None:
            continue
        source_kind = _normalize_kind(entities[source_id]["hierarchy"])
        target_kind = _normalize_kind(entities[resolved]["hierarchy"])
        if entities[source_id].get("layer_scope") != entities[resolved].get("layer_scope"):
            continue
        if (source_kind, verb, target_kind) == ("BO", "maps_to", "BO"):
            messages.append((ValidationStatus.PASS, f"relations.reverse: 关联对象由消费方声明 {resolved}"))
            continue
        if shared_edge_rules.subdomain_parent(source_kind, verb, target_kind):
            continue
        if (source_kind, verb, target_kind) in cross_one:
            messages.append((ValidationStatus.LAYER_CROSS, f"relations.reverse: 跨层单侧例外 {verb} -> {resolved}"))
            continue
        reverse_verb = inverse.get(verb)
        if reverse_verb and (resolved, reverse_verb, source_id) not in reverse_pairs:
            messages.append((ValidationStatus.FAIL, f"relations.reverse: 缺少 {resolved}.{reverse_verb} -> {source_id}"))
        else:
            messages.append((ValidationStatus.PASS, f"relations.reverse: {verb} -> {resolved}"))
    return _report(messages), entities


def build_graph_bundle(config: Any, schema: Any, sources: Iterable[Any] | None = None) -> GraphBundle:
    """Build all five graph roles from Markdown sources and schema."""
    config = _normalize_config(config)
    data = _data(schema)
    dataset = Dataset()
    for graph in (GraphIRI.META, GraphIRI.DOMAIN, GraphIRI.ASSERTED, GraphIRI.INFERRED, GraphIRI.FEDERATION):
        dataset.graph(graph.value)
    bundle = GraphBundle(dataset=dataset, schema=schema)
    _add_ontology(bundle, schema)
    sections = _sections_from_sources(sources, config) if sources is not None else _discover_sections(config)
    bundle.sources = tuple(unique_sources(section.as_source() for section in sections))
    report, entities = _build_asserted(bundle, schema, sections, config)
    bundle.entities = entities
    federation_report = _build_federation(bundle, config)
    bundle.federation_report = federation_report
    bundle.report = _combine_reports(report, federation_report)
    perspective = (config or {}).get("perspective") if isinstance(config, Mapping) else None
    if perspective and bundle.shapes is not None:
        bundle.shapes = apply_perspective(bundle.shapes, data, perspective)
        bundle.perspective = perspective
    return bundle


def _combine_reports(*reports: Any) -> Any:
    from modules.knowledge.ontology.model.status import aggregate_status
    values = []
    messages = []
    for report in reports:
        if report is None:
            continue
        values.append(report.status)
        messages.extend(report.messages)
    return type(reports[0])(aggregate_status(values), tuple(messages)) if reports else None


def graph_quad(graph: GraphIRI, triple: tuple, sources: Iterable[Source], *, origin: str = "asserted") -> Any:
    """Convert an RDFLib triple to the strict SQLite ``Quad`` model."""
    from modules.knowledge.ontology.model.terms import Quad
    subject, predicate, obj = triple
    def term(value):
        if isinstance(value, Literal):
            return Term(TermKind.LITERAL, str(value), value.datatype and str(value.datatype), value.language)
        if isinstance(value, URIRef):
            return Term(TermKind.IRI, str(value))
        return Term(TermKind.BLANK, str(value))
    return Quad(graph, term(subject), term(predicate), term(obj), tuple(sources), origin=origin)
