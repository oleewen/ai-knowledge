"""Load and generate from the ontology machine-schema SSOT.

Only ``agent/ontology/schema.json`` carries machine semantic rules. Legacy
1.x schemas are readable through the explicit ``load_legacy_schema`` API.
TTL, SHACL, profile JSON Schema, and capability JSON are derived artifacts.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, XSD

REPO_ROOT = Path(__file__).resolve().parents[5]
DEFAULT_SCHEMA_PATH = REPO_ROOT / "agent/ontology/schema.json"
DEFAULT_META_SCHEMA_PATH = REPO_ROOT / "agent/ontology/schema.schema.json"

TOP_LEVEL_KEYS = (
    "schema_version",
    "namespace",
    "graphs",
    "classes",
    "properties",
    "behaviors",
    "axioms",
    "relations",
    "cardinality",
    "profiles",
    "identity",
    "paths",
    "inference",
    "capabilities",
    "build",
)
LEGACY_TOP_LEVEL_KEYS = tuple(key for key in TOP_LEVEL_KEYS if key not in {"behaviors", "axioms"})
GRAPH_IRIS = {
    "meta": "urn:ai-knowledge:graph:meta",
    "domain": "urn:ai-knowledge:graph:domain",
    "asserted": "urn:ai-knowledge:graph:asserted",
    "inferred": "urn:ai-knowledge:graph:inferred",
    "federation": "urn:ai-knowledge:graph:federation",
}
LEGACY_GRAPH_IRIS = {
    "ontology": "urn:ai-knowledge:graph:ontology",
    "asserted": "urn:ai-knowledge:graph:asserted",
    "inferred": "urn:ai-knowledge:graph:inferred",
    "federation": "urn:ai-knowledge:graph:federation",
}
GRAPH_KEYS = set(GRAPH_IRIS)


@dataclass(frozen=True)
class Schema(Mapping[str, Any]):
    """Validated schema mapping with its source path."""

    data: Mapping[str, Any]
    path: Path

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)


@dataclass(frozen=True)
class GenerationResult:
    """Generated artifact locations and build provenance."""

    source_hash: str
    generator_version: str
    build_id: str
    files: Mapping[str, Path]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _resolve_ref(root: Mapping[str, Any], ref: str) -> Mapping[str, Any]:
    _require(ref.startswith("#/"), f"unsupported schema ref: {ref}")
    value: Any = root
    for part in ref[2:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        _require(isinstance(value, Mapping) and key in value, f"unresolved schema ref: {ref}")
        value = value[key]
    _require(isinstance(value, Mapping) or isinstance(value, bool), f"invalid schema ref: {ref}")
    return value


def _json_type_matches(value: object, expected: str) -> bool:
    checks = {
        "object": lambda: isinstance(value, Mapping),
        "array": lambda: isinstance(value, list),
        "string": lambda: isinstance(value, str),
        "integer": lambda: isinstance(value, int) and not isinstance(value, bool),
        "number": lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": lambda: isinstance(value, bool),
        "null": lambda: value is None,
    }
    _require(expected in checks, f"unsupported JSON Schema type: {expected}")
    return checks[expected]()


# Keywords this validator actually enforces.  Anything else must be rejected
# instead of silently ignored, so a meta-schema can never declare a constraint
# that no consumer checks.
_SUPPORTED_KEYWORDS = frozenset({
    "$ref",
    "anyOf",
    "type",
    "const",
    "enum",
    "minLength",
    "pattern",
    "minItems",
    "maxItems",
    "uniqueItems",
    "prefixItems",
    "items",
    "minProperties",
    "required",
    "properties",
    "additionalProperties",
    "minimum",
    "maximum",
})
# Annotation-only keywords: they carry no validation semantics in this subset.
_ANNOTATION_KEYWORDS = frozenset({
    "$schema",
    "$id",
    "$anchor",
    "$defs",
    "$comment",
    "title",
    "description",
    "default",
    "examples",
    "deprecated",
    "readOnly",
    "writeOnly",
})


def _reject_unsupported_keywords(schema: Mapping[str, Any], path: str) -> None:
    for key in schema:
        if key in _SUPPORTED_KEYWORDS or key in _ANNOTATION_KEYWORDS:
            continue
        raise ValueError(f"{path}: unsupported meta-schema keyword: {key}")


def _check_schema_tree(schema: Any, path: str = "$") -> None:
    """Reject unsupported keywords everywhere in a meta-schema, including ``$defs``."""
    if not isinstance(schema, Mapping):
        return
    _reject_unsupported_keywords(schema, path)
    for name, child in (schema.get("properties") or {}).items():
        if isinstance(child, Mapping):
            _check_schema_tree(child, f"{path}.{name}")
    for key in ("items", "additionalProperties"):
        child = schema.get(key)
        if isinstance(child, Mapping):
            _check_schema_tree(child, f"{path}.{key}")
    for key in ("anyOf", "prefixItems"):
        for index, child in enumerate(schema.get(key) or ()):
            _check_schema_tree(child, f"{path}.{key}[{index}]")
    for name, child in (schema.get("$defs") or {}).items():
        _check_schema_tree(child, f"{path}.$defs.{name}")


def _validate_json_instance(instance: Any, schema: Any, root: Mapping[str, Any], path: str = "$") -> None:
    if schema is True:
        return
    _require(schema is not False, f"{path}: schema is false")
    _require(isinstance(schema, Mapping), f"{path}: schema must be an object or boolean")
    _reject_unsupported_keywords(schema, path)
    if "$ref" in schema:

        _validate_json_instance(instance, _resolve_ref(root, schema["$ref"]), root, path)
        return
    if "anyOf" in schema:
        errors = []
        for candidate in schema["anyOf"]:
            try:
                _validate_json_instance(instance, candidate, root, path)
                break
            except ValueError as exc:
                errors.append(str(exc))
        else:
            raise ValueError(f"{path}: anyOf failed: {'; '.join(errors)}")
    expected_type = schema.get("type")
    if expected_type:
        _require(_json_type_matches(instance, expected_type),
                 f"{path}: expected {expected_type}, got {type(instance).__name__}")
    if "const" in schema:
        _require(instance == schema["const"],
                 f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema:
        _require(instance in schema["enum"], f"{path}: value not in enum")
    if isinstance(instance, str):
        _require(len(instance) >= schema.get("minLength", 0),
                 f"{path}: string shorter than minLength")
        if "pattern" in schema:
            _require(re.search(schema["pattern"], instance) is not None,
                     f"{path}: string does not match pattern")
    if isinstance(instance, list):
        _require(len(instance) >= schema.get("minItems", 0),
                 f"{path}: array shorter than minItems")
        if "maxItems" in schema:
            _require(len(instance) <= schema["maxItems"], f"{path}: array longer than maxItems")
        if schema.get("uniqueItems"):
            serialized = [json.dumps(item, sort_keys=True) for item in instance]
            _require(len(serialized) == len(set(serialized)), f"{path}: array items are not unique")
        prefix = schema.get("prefixItems", [])
        for index, item_schema in enumerate(prefix[:len(instance)]):
            _validate_json_instance(instance[index], item_schema, root, f"{path}[{index}]")
        if "items" in schema:
            for index in range(len(prefix), len(instance)):
                _validate_json_instance(instance[index], schema["items"], root, f"{path}[{index}]")
    if isinstance(instance, Mapping):
        if "minProperties" in schema:
            _require(len(instance) >= schema["minProperties"], f"{path}: object has too few properties")
        for key in schema.get("required", []):
            _require(key in instance, f"{path}: missing required property {key}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            child_path = f"{path}.{key}"
            if key in properties:
                _validate_json_instance(value, properties[key], root, child_path)
            elif additional is False:
                raise ValueError(f"{child_path}: unexpected property")
            elif isinstance(additional, Mapping):
                _validate_json_instance(value, additional, root, child_path)
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema:
            _require(instance >= schema["minimum"], f"{path}: value below minimum")
        if "maximum" in schema:
            _require(instance <= schema["maximum"], f"{path}: value above maximum")


def _meta_schema_path(schema_path: Path) -> Path:
    sibling = schema_path.with_name("schema.schema.json")
    return sibling if sibling.is_file() else DEFAULT_META_SCHEMA_PATH


def _digest(algorithm: str, payload: bytes) -> str:
    try:
        return hashlib.new(algorithm, payload).hexdigest()
    except ValueError as exc:
        raise ValueError(f"unsupported hash algorithm: {algorithm}") from exc


def validate_timestamp(value: str) -> None:
    """Require ISO8601 with an explicit ``Z`` or numeric UTC offset."""
    _require(isinstance(value, str) and bool(value), "timestamp must be a non-empty string")
    parse_value = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(parse_value)
    except ValueError as exc:
        raise ValueError(f"timestamp is not ISO8601: {value}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"timestamp requires explicit timezone: {value}")


def _hierarchy_values(schema: Mapping[str, Any]) -> list[str]:
    values: list[str] = []
    for item in schema["classes"]["types"]:
        if item.get("abstract"):
            values.extend(f"{item['hierarchy']}-L{level['level']}" for level in item.get("levels", []))
        else:
            values.append(item["hierarchy"])
    return values


def _validate_properties_v2(properties: Mapping[str, Any]) -> None:
    _require(isinstance(properties, Mapping), "properties must be an object")
    _require(set(properties) == {"meta", "data", "relations"},
             "properties must define exactly meta/data/relations")
    _require("verbs" not in properties, "properties.verbs is not supported by schema v2")
    for key in ("meta", "data", "relations"):
        _require(isinstance(properties[key], Mapping), f"properties.{key} must be an object")


def _validate_properties_legacy(properties: Mapping[str, Any]) -> None:
    _require(isinstance(properties, Mapping), "properties must be an object")
    verbs = properties.get("verbs", [])
    _require(isinstance(verbs, list) and bool(verbs), "properties.verbs is required")
    for item in verbs:
        _require(isinstance(item, Mapping), "property record must be an object")
        for key in ("verb", "reverse", "note"):
            _require(isinstance(item.get(key), str) and bool(item[key]), f"property record missing {key}")


def _validate_schema_common(
    schema: Mapping[str, Any],
    *,
    top_level_keys: tuple[str, ...],
    expected_version: str,
    graph_iris: Mapping[str, str],
    validate_properties,
) -> None:
    """Validate schema semantics shared by current and legacy contracts."""
    _require(isinstance(schema, Mapping), "schema must be an object")
    missing = [key for key in top_level_keys if key not in schema]
    _require(not missing, "schema missing top-level keys: " + ", ".join(missing))
    _require(schema["schema_version"] == expected_version,
             f"schema_version must be {expected_version}")

    namespace = schema["namespace"]
    _require(isinstance(namespace, Mapping), "namespace must be an object")
    for key in ("ontology", "shacl", "entity_iri_template", "uuid5_namespace"):
        _require(isinstance(namespace.get(key), str) and bool(namespace[key]), f"namespace.{key} is required")
    graphs = schema["graphs"]
    _require(isinstance(graphs, Mapping) and set(graphs) == set(graph_iris),
             "graphs must define " + "/".join(graph_iris))
    _require(all(graphs[key] == iri for key, iri in graph_iris.items()),
             "graph IRIs must match the schema contract")

    classes = schema["classes"]
    _require(isinstance(classes, Mapping), "classes must be an object")
    perspectives = classes.get("perspectives", [])
    layers = classes.get("layers", [])
    types = classes.get("types", [])
    labels = classes.get("labels", {})
    _require(isinstance(perspectives, list) and bool(perspectives), "classes.perspectives is required")
    _require(isinstance(layers, list) and bool(layers), "classes.layers is required")
    _require(isinstance(types, list) and bool(types), "classes.types is required")
    _require(isinstance(labels, Mapping), "classes.labels is required")
    _require(set(labels.get("perspectives", {})) == set(perspectives),
             "classes.labels.perspectives must cover perspectives")
    _require(set(labels.get("layers", {})) == set(layers),
             "classes.labels.layers must cover layers")
    seen_hierarchies: set[str] = set()
    for item in types:
        _require(isinstance(item, Mapping), "class record must be an object")
        for key in ("hierarchy", "type", "perspective", "label"):
            _require(isinstance(item.get(key), str) and bool(item[key]), f"class record missing {key}")
        _require(item["perspective"] in perspectives, f"unknown perspective: {item['perspective']}")
        if "layer" in item:
            _require(item["layer"] in layers, f"unknown layer: {item['layer']}")
        _require(item["hierarchy"] not in seen_hierarchies, f"duplicate hierarchy: {item['hierarchy']}")
        seen_hierarchies.add(item["hierarchy"])
        if item["hierarchy"] == "BSD":
            _require(item.get("abstract") is True, "BSD must be schema classification only")
            _require([level.get("level") for level in item.get("levels", [])] == [1, 2, 3],
                     "BSD must declare concrete levels 1, 2, 3")
            _require(all(level.get("layer") in layers for level in item["levels"]),
                     "BSD levels must have valid layers")

    validate_properties(schema["properties"])

    relations = schema["relations"]
    _require(isinstance(relations, Mapping), "relations must be an object")
    _require(isinstance(relations.get("allowed_edges"), Mapping), "relations.allowed_edges is required")
    for key in ("forbidden", "forbidden_edges", "cross_layer_backwrite", "cross_layer_oneside"):
        _require(isinstance(relations.get(key), list), f"relations.{key} must be an array")

    cardinality = schema["cardinality"]
    _require(isinstance(cardinality, Mapping), "cardinality must be an object")
    for key in ("one_repo_one", "one_to_one", "many_to_one", "one_to_many", "exactly_one"):
        _require(isinstance(cardinality.get(key), list), f"cardinality.{key} must be an array")


    profiles = schema["profiles"]
    _require(isinstance(profiles, Mapping) and isinstance(profiles.get("entity"), Mapping),
             "profiles.entity is required")
    entity_profile = profiles["entity"]
    _require(isinstance(entity_profile.get("nested_key"), str) and bool(entity_profile["nested_key"]),
             "profile nested key is required")
    metadata_fields = entity_profile.get("metadata_fields")
    _require(isinstance(metadata_fields, Mapping), "profile metadata_fields is required")
    required = {name for name, spec in metadata_fields.items() if spec.get("required") is True}
    _require(bool(required), "profile metadata_fields must declare required fields")
    _require(metadata_fields.get("full_id", {}).get("identity") is True,
             "profile full_id must be the identity field")
    timestamp = metadata_fields.get("timestamp", {})
    _require(timestamp.get("timezone") == "required" and timestamp.get("naive") == "reject",
             "timestamp policy must require explicit timezone")
    hierarchy_spec = metadata_fields.get("hierarchy", {})
    expected_hierarchies = set(_hierarchy_values(schema))
    abstract_hierarchies = {
        item["hierarchy"] for item in types if item.get("abstract") is True
    }
    concrete_abstract_hierarchies = {
        hierarchy for hierarchy in expected_hierarchies
        if any(hierarchy.startswith(f"{abstract}-") for abstract in abstract_hierarchies)
    }
    _require(set(hierarchy_spec.get("abstract_values_excluded", [])) == abstract_hierarchies,
             "profile hierarchy must exclude every abstract class hierarchy")
    _require(set(hierarchy_spec.get("concrete_values_include", [])) == concrete_abstract_hierarchies,
             "profile hierarchy must include every concrete abstract-class hierarchy")
    profile_fields = entity_profile.get("fields")
    _require(isinstance(profile_fields, Mapping), "profile fields must be an object")
    _require(set(profile_fields) == expected_hierarchies,
             "profile fields must match concrete entity hierarchies")

    identity = schema["identity"]
    for key in ("authority", "node_key"):
        _require(isinstance(identity.get(key), str) and bool(identity[key]),
                 f"identity.{key} is required")
    _require(isinstance(identity.get("scoped_hosts"), Mapping) and bool(identity["scoped_hosts"]),
             "identity.scoped_hosts is required")
    _require(all(isinstance(value, str) and bool(value) for value in identity["scoped_hosts"].values()),
             "identity scoped hosts must be strings")
    _require(schema["paths"].get("full_id_is_href") is False, "full_id must not be a href")

    inference = schema["inference"]
    for key in ("engine", "version", "input_graph", "output_graph"):
        _require(isinstance(inference.get(key), str) and bool(inference[key]),
                 f"inference.{key} is required")

    sparql = schema["capabilities"]["sparql"]
    limits = sparql.get("limits", {})
    _require(isinstance(limits, Mapping) and bool(limits), "SPARQL capability limits are required")
    _require(all(isinstance(value, int) and value > 0 for value in limits.values()),
             "SPARQL capability limits must be positive integers")
    _require(isinstance(sparql.get("supported"), list) and bool(sparql["supported"]),
             "SPARQL supported capabilities are required")

    build = schema["build"]
    metadata_policy = build.get("metadata", [])
    _require(isinstance(metadata_policy, list) and bool(metadata_policy),
             "build metadata policy is required")
    _require(all(isinstance(value, str) and bool(value) for value in metadata_policy),
             "build metadata names must be strings")
    _require(isinstance(build.get("source_hash_algorithm"), str) and bool(build["source_hash_algorithm"]),
             "source hash algorithm is required")
    _require(isinstance(build.get("generator_version"), str) and bool(build["generator_version"]),
             "generator_version is required")


def validate_schema(schema: Mapping[str, Any]) -> None:
    """Validate a 2.x schema contract without external JSON Schema dependencies."""
    _validate_schema_common(
        schema,
        top_level_keys=TOP_LEVEL_KEYS,
        expected_version="2.0.0",
        graph_iris=GRAPH_IRIS,
        validate_properties=_validate_properties_v2,
    )
    for key in ("behaviors", "axioms"):
        _require(isinstance(schema[key], Mapping), f"{key} must be an object")


def validate_legacy_schema(schema: Mapping[str, Any]) -> None:
    """Validate the read-only 1.x schema contract."""
    _validate_schema_common(
        schema,
        top_level_keys=LEGACY_TOP_LEVEL_KEYS,
        expected_version="1.0.0",
        graph_iris=LEGACY_GRAPH_IRIS,
        validate_properties=_validate_properties_legacy,
    )


def _load_validated_schema(path: Path, validator) -> Schema:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        meta_path = _meta_schema_path(path)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load schema {path}: {exc}") from exc
    _require(isinstance(data, Mapping), "schema root must be an object")
    _require(isinstance(meta, Mapping), "schema meta-schema root must be an object")
    _check_schema_tree(meta)
    _validate_json_instance(data, meta, meta)

    validator(data)
    return Schema(data=data, path=path)


def load_schema(path: Path) -> Schema:
    """Load, meta-schema validate, and semantically validate a 2.x schema."""
    return _load_validated_schema(path, validate_schema)


def load_legacy_schema(path: Path) -> Schema:
    """Load a 1.x schema through the explicit read-only compatibility path."""
    return _load_validated_schema(path, validate_legacy_schema)


def default_schema_data() -> Mapping[str, Any]:
    """Load the repository schema policy for low-level callers without a policy."""
    return json.loads(DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))


def schema_source_hash(path: Path) -> str:
    """Return the configured hash of the exact schema bytes."""
    path = Path(path)
    schema = load_schema(path)
    return _digest(schema["build"]["source_hash_algorithm"], path.read_bytes())


def build_id(schema: Any, source_hash: str, explicit: str | None = None) -> str:
    """Return the schema-policy build ID for one source hash."""
    data = schema.data if isinstance(schema, Schema) else schema
    _require(isinstance(data, Mapping), "schema must be a mapping")
    return _build_id(data, source_hash, explicit)


def layer_ranks(schema: Any) -> dict[str, int]:
    """Return the canonical hierarchy order declared by the schema."""
    data = schema.data if isinstance(schema, Schema) else schema
    layers = data.get("classes", {}).get("layers", []) if isinstance(data, Mapping) else []
    return {str(name): index for index, name in enumerate(layers)}


def _build_id(schema: Mapping[str, Any], source_hash: str, explicit: str | None) -> str:
    if explicit is not None:
        _require(isinstance(explicit, str) and bool(explicit), "build_id must be non-empty")
        return explicit
    policy = schema["build"]["build_id"]
    values = {
        "generator_version": schema["build"]["generator_version"],
        "source_hash": source_hash,
    }
    payload = "\0".join(str(values[name]) for name in policy["inputs"]).encode("utf-8")
    digest = _digest(policy["algorithm"], payload)[: int(policy["digest_length"])]
    return f"{policy['prefix']}{digest}"


def _add_metadata(graph: Graph, metadata: Mapping[str, str], ak: Namespace) -> None:
    graph.add((ak.Ontology, ak.sourceHash, Literal(metadata["source_hash"])))
    graph.add((ak.Ontology, ak.generatorVersion, Literal(metadata["generator_version"])))
    graph.add((ak.Ontology, ak.buildId, Literal(metadata["build_id"])))


def _build_vocabulary(schema: Mapping[str, Any]) -> Graph:
    ak = Namespace(schema["namespace"]["ontology"])
    graph = Graph()
    for namespace, prefix in ((RDF, "rdf"), (RDFS, "rdfs"), (ak, "ak"), (XSD, "xsd")):
        graph.bind(prefix, namespace)

    classes = schema["classes"]
    for perspective in classes["perspectives"]:
        cls = ak[perspective.capitalize() + "Perspective"]
        graph.add((cls, RDF.type, RDFS.Class))
        graph.add((cls, RDFS.label, Literal(classes["labels"]["perspectives"][perspective], lang="zh")))

    for layer in classes["layers"]:
        cls = ak[layer.capitalize() + "Layer"]
        graph.add((cls, RDF.type, RDFS.Class))
        graph.add((cls, RDFS.label, Literal(classes["labels"]["layers"][layer], lang="zh")))

    graph.add((ak.Entity, RDF.type, RDFS.Class))
    graph.add((ak.Entity, RDFS.label, Literal("知识实体", lang="zh")))

    for item in classes["types"]:
        cls = ak[item["hierarchy"]]
        graph.add((cls, RDF.type, RDFS.Class))
        graph.add((cls, RDFS.subClassOf, ak.Entity))
        graph.add((cls, RDFS.label, Literal(item["label"], lang="zh")))
        graph.add((cls, ak.type, Literal(item["type"])))
        graph.add((cls, ak.perspective, ak[item["perspective"].capitalize() + "Perspective"]))
        if "layer" in item:
            graph.add((cls, ak.layer, ak[item["layer"].capitalize() + "Layer"]))
        for level in item.get("levels", []):
            sub = ak[f"{item['hierarchy']}-L{level['level']}"]
            graph.add((sub, RDF.type, RDFS.Class))
            graph.add((sub, RDFS.subClassOf, cls))
            graph.add((sub, ak.level, Literal(level["level"], datatype=XSD.integer)))
            graph.add((sub, ak.layer, ak[level["layer"].capitalize() + "Layer"]))

    for item in schema["properties"]["verbs"]:
        prop = ak[item["verb"]]
        graph.add((prop, RDF.type, RDF.Property))
        graph.add((prop, ak.reverse, ak[item["reverse"]]))
        graph.add((prop, RDFS.comment, Literal(item["note"], lang="zh")))
    return graph


def _build_shapes(schema: Mapping[str, Any]) -> Graph:
    ak = Namespace(schema["namespace"]["ontology"])
    sh = Namespace(schema["namespace"]["shacl"])
    graph = Graph()
    for namespace, prefix in ((RDF, "rdf"), (RDFS, "rdfs"), (ak, "ak"), (sh, "sh"), (XSD, "xsd")):
        graph.bind(prefix, namespace)

    for hierarchy, spec in schema["profiles"]["entity"]["fields"].items():
        shape = ak[hierarchy + "Shape"]
        graph.add((shape, RDF.type, sh.NodeShape))
        graph.add((shape, sh.targetClass, ak[hierarchy]))
        graph.add((shape, RDFS.label, Literal(hierarchy, lang="zh")))

        def add_property(field: str, required: bool) -> None:
            target = None
            if "→" in field:
                field, target = field.split("→", 1)
            prop = ak[field]
            property_shape = URIRef(f"{shape}#{field}")
            graph.add((property_shape, RDF.type, sh.PropertyShape))
            graph.add((property_shape, sh.path, prop))
            if required:
                graph.add((property_shape, sh.minCount, Literal(1)))
            if target:
                graph.add((property_shape, sh["class"], ak[target]))
            graph.add((shape, sh.property, property_shape))

        for field in spec.get("required", []):
            add_property(field, True)
        for field in spec.get("optional", []):
            add_property(field, False)
        for field in spec.get("forbidden", []):
            verb, target = (field.split("→", 1) + [None])[:2] if "→" in field else (field, None)
            nested = URIRef(f"{shape}#not_{verb}")
            graph.add((nested, RDF.type, sh.NodeShape))
            nested_property = URIRef(f"{nested}#{verb}")
            graph.add((nested_property, RDF.type, sh.PropertyShape))
            graph.add((nested_property, sh.path, ak[verb]))
            graph.add((nested_property, sh.minCount, Literal(1)))
            if target:
                graph.add((nested_property, sh["class"], ak[target]))
            graph.add((nested, sh.property, nested_property))
            graph.add((shape, sh["not"], nested))

    perspectives = {item["hierarchy"]: item["perspective"] for item in schema["classes"]["types"]}
    for item in schema["classes"]["types"]:
        for level in item.get("levels", []):
            perspectives[f"{item['hierarchy']}-L{level['level']}"] = item["perspective"]
    for hierarchy in schema["profiles"]["entity"]["fields"]:
        owner = perspectives.get(hierarchy)
        if owner:
            graph.add((ak[hierarchy + "Shape"], ak.perspective,
                       ak[owner.capitalize() + "Perspective"]))

    cross_layer = ak["NoCrossLayerWritebackShape"]
    graph.add((cross_layer, RDF.type, sh.NodeShape))
    graph.add((cross_layer, sh.targetClass, ak.Entity))
    graph.add((cross_layer, RDFS.label, Literal("跨层回写禁则", lang="zh")))
    constraint = URIRef(f"{cross_layer}#constraint")
    graph.add((constraint, RDF.type, sh.SPARQLConstraint))
    graph.add((constraint, sh.message, Literal(
        "跨层回写禁则：目标首次定义层低于宿主层时，宿主不得登记反向边", lang="zh")))
    graph.add((cross_layer, sh.sparql, constraint))
    select = (
        "SELECT $this ?path ?target WHERE { "
        "$this ?path ?target . "
        f"$this <{ak}layerRank> ?hostRank . "
        f"?target <{ak}layerRank> ?targetRank . "
        f"FILTER(?path IN (<{ak}children>, <{ak}implemented_by>, <{ak}mapped_by>, "
        f"<{ak}supported_by>, <{ak}used_by>, <{ak}depended_by>)) "
        "FILTER(?targetRank > ?hostRank) }"
    )
    graph.add((constraint, sh.select, Literal(select)))

    cardinality = schema["cardinality"]
    for rule in cardinality.get("one_to_one", []):
        property_shape = URIRef(f"{ak[rule['source'] + 'Shape']}#{rule['verb']}")
        if (property_shape, RDF.type, sh.PropertyShape) in graph:
            graph.add((property_shape, sh.maxCount, Literal(1)))
    for rule in cardinality.get("exactly_one", []):
        property_shape = URIRef(f"{ak[rule['source'] + 'Shape']}#{rule['verb']}")
        if (property_shape, RDF.type, sh.PropertyShape) in graph:
            graph.add((property_shape, sh.minCount, Literal(1)))
            graph.add((property_shape, sh.maxCount, Literal(1)))
    return graph


def _metadata(schema: Mapping[str, Any], source_hash: str, build_id: str) -> dict[str, str]:
    return {
        "source_hash": source_hash,
        "generator_version": schema["build"]["generator_version"],
        "build_id": build_id,
    }


def _ttl_text(graph: Graph, metadata: Mapping[str, str]) -> str:
    header = (
        f"# source-hash: {metadata['source_hash']}\n"
        f"# generator-version: {metadata['generator_version']}\n"
        f"# build-id: {metadata['build_id']}\n"
        "# perspective: all\n"
    )
    return header + graph.serialize(format="turtle")



def _profile_schema(schema: Mapping[str, Any], metadata: Mapping[str, str]) -> dict[str, Any]:
    entity = schema["profiles"]["entity"]
    descriptors = entity["metadata_fields"]
    properties: dict[str, Any] = {}
    required: list[str] = []
    for name, spec in descriptors.items():
        if spec.get("required") is True:
            required.append(name)
        prop: dict[str, Any] = {"type": spec["type"]}
        if "min_length" in spec:
            prop["minLength"] = spec["min_length"]
        if "enum" in spec:
            prop["enum"] = copy.deepcopy(spec["enum"])
        if name == "type":
            prop["enum"] = list(dict.fromkeys(item["type"] for item in schema["classes"]["types"]))
        if name == "hierarchy":
            prop["enum"] = _hierarchy_values(schema)
        if name == "tags":
            prop["items"] = {"type": spec["items"]}
            prop["default"] = copy.deepcopy(spec.get("default", []))
        if name == "timestamp":
            prop["format"] = "date-time"
            prop["pattern"] = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T.*(?:Z|[+-][0-9]{2}:[0-9]{2})$"
        properties[name] = prop

    inner = {
        "type": "object",
        "additionalProperties": False,
        "required": required,
        "properties": properties,
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://ai-knowledge.local/schema/profile.schema.json",
        "title": "Ontology Profile v2",
        "description": "Generated from agent/semantics/ontology/schema.json; non-authoritative.",
        "metadata": dict(metadata),
        "type": "object",
        "additionalProperties": False,
        "required": [entity["nested_key"]],
        "properties": {entity["nested_key"]: inner},
    }


def _capabilities(schema: Mapping[str, Any], metadata: Mapping[str, str]) -> dict[str, Any]:
    payload = {"metadata": dict(metadata)}
    payload.update(copy.deepcopy(schema["capabilities"]))
    return payload


def apply_perspective(shapes: Graph, schema: Mapping[str, Any], perspective: str) -> Graph:
    """Return shapes with targetClass only for the selected perspective."""
    ak = Namespace(schema["namespace"]["ontology"])
    sh = Namespace(schema["namespace"]["shacl"])
    perspectives = {
        item["hierarchy"]: item["perspective"]
        for item in schema["classes"]["types"]
    }
    for item in schema["classes"]["types"]:
        for level in item.get("levels", []):
            perspectives[f"{item['hierarchy']}-L{level['level']}"] = item["perspective"]
    for hierarchy, owner in perspectives.items():
        if owner != perspective:
            shapes.remove((ak[hierarchy + "Shape"], sh.targetClass, None))
    return shapes


def generate_artifacts(
    schema_path: Path,
    out_dir: Path,
    *,
    build_id: str | None = None,
) -> GenerationResult:
    """Generate all derived views from schema.json."""
    schema = load_schema(Path(schema_path))
    source_hash = schema_source_hash(Path(schema_path))
    generated_build_id = _build_id(schema, source_hash, build_id)
    metadata = _metadata(schema, source_hash, generated_build_id)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    vocabulary = _build_vocabulary(schema)
    shapes = _build_shapes(schema)
    ak = Namespace(schema["namespace"]["ontology"])
    _add_metadata(vocabulary, metadata, ak)
    _add_metadata(shapes, metadata, ak)

    files = {
        "vocabulary.ttl": out / "vocabulary.ttl",
        "shapes.ttl": out / "shapes.ttl",
        "profile.schema.json": out / "profile.schema.json",
        "capabilities.json": out / "capabilities.json",
    }
    files["vocabulary.ttl"].write_text(_ttl_text(vocabulary, metadata), encoding="utf-8")
    files["shapes.ttl"].write_text(_ttl_text(shapes, metadata), encoding="utf-8")
    files["profile.schema.json"].write_text(
        json.dumps(_profile_schema(schema, metadata), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    files["capabilities.json"].write_text(
        json.dumps(_capabilities(schema, metadata), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return GenerationResult(
        source_hash=source_hash,
        generator_version=metadata["generator_version"],
        build_id=generated_build_id,
        files=files,
    )
