"""Load and generate from the ontology machine-schema SSOT.

Only ``agent/modules/knowledge/ontology/model/schemas/schema.json`` carries machine semantic rules. Legacy
1.x schemas are readable through the explicit ``load_legacy_schema`` API.
TTL, SHACL, profile JSON Schema, and capability JSON are derived artifacts.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, XSD

from modules.knowledge.ontology.model.errors import ConfigError
from modules.knowledge.ontology.model.src import loader
from modules.knowledge.ontology.model.status import ValidationReport, ValidationStatus

DEFAULT_SCHEMA_PATH = loader.V2_SCHEMA_PATH
DEFAULT_META_SCHEMA_PATH = loader.V2_META_SCHEMA_PATH

TOP_LEVEL_KEYS = (
    "version",
    "ontology_id",
    "namespace",
    "extends",
    "graphs",
    "classes",
    "properties",
    "behaviors",
    "axioms",
    "relations",
    "constraints",
    "cardinality",
    "profiles",
    "identity",
    "paths",
    "inference",
    "capabilities",
    "build",
)
LEGACY_TOP_LEVEL_KEYS = tuple(
    key for key in TOP_LEVEL_KEYS if key not in {"behaviors", "axioms", "ontology_id", "extends", "constraints"}
)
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

# behaviors 声明模型。JSON Schema（schema.schema.json）与本模块共享同一契约：
# 键集合、必填键与类型在两层完全一致；本模块额外执行 JSON Schema 子集无法表达的
# 引用校验（owner_class / state / scope）。
BEHAVIOR_SCOPES = ("meta", "domain")
BEHAVIOR_REQUIRED_KEYS = ("label", "owner_class", "kind")
BEHAVIOR_ALLOWED_KEYS = frozenset({
    "label",
    "owner_class",
    "kind",
    "inputs",
    "outputs",
    "preconditions",
    "effects",
    "states",
    "transitions",
    "process",
    "realizes",
    "source",
})
BEHAVIOR_STRING_LIST_KEYS = ("inputs", "outputs", "preconditions", "effects")
BEHAVIOR_OPTIONAL_STRING_KEYS = ("process", "realizes", "source")
BEHAVIOR_STATE_REQUIRED_KEYS = ("label",)
BEHAVIOR_STATE_ALLOWED_KEYS = frozenset({"label", "initial", "final", "invariants"})
BEHAVIOR_TRANSITION_REQUIRED_KEYS = ("from", "to")
BEHAVIOR_TRANSITION_ALLOWED_KEYS = frozenset({"from", "to", "event", "guard", "effects", "rules"})
BEHAVIOR_TRANSITION_STRING_LIST_KEYS = ("guard", "effects", "rules")
_CLASS_STRUCTURE_KEYS = frozenset({"perspectives", "layers", "types", "labels"})

# axioms 公理模型。JSON Schema（schema.schema.json）与本模块共享同一契约：
# 键集合、必填键、kind/scope 枚举在两层完全一致；本模块额外执行 JSON Schema
# 子集无法表达的引用校验（TBox 术语、ABox 拒绝、domain 元类拒绝、派生重复）。
AXIOM_SCOPES = ("meta", "domain")
AXIOM_KINDS = (
    "subClassOf",
    "subPropertyOf",
    "inverseOf",
    "domain",
    "range",
    "disjointWith",
    "equivalentClass",
    "equivalentProperty",
)
AXIOM_DERIVABLE_KINDS = ("subClassOf", "subPropertyOf", "inverseOf", "domain", "range")
AXIOM_CLASS_KINDS = ("subClassOf", "disjointWith", "equivalentClass")
AXIOM_PROPERTY_KINDS = ("subPropertyOf", "inverseOf", "equivalentProperty")
AXIOM_PROPERTY_CLASS_KINDS = ("domain", "range")
AXIOM_REQUIRED_KEYS = ("kind", "subject", "object", "scope", "source", "rule_id")
AXIOM_ALLOWED_KEYS = frozenset(AXIOM_REQUIRED_KEYS)
AXIOM_PREDICATES = {
    "subClassOf": RDFS.subClassOf,
    "subPropertyOf": RDFS.subPropertyOf,
    "inverseOf": OWL.inverseOf,
    "domain": RDFS.domain,
    "range": RDFS.range,
    "disjointWith": OWL.disjointWith,
    "equivalentClass": OWL.equivalentClass,
    "equivalentProperty": OWL.equivalentProperty,
}
_AXIOM_ID_SLUG = re.compile(r"[^0-9A-Za-z]+")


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
class DomainClass:
    """Resolved domain class and its registered meta-class anchor."""

    class_id: str
    domain_class: str
    meta_class: str
    hierarchy: str
    label: str | None = None


@dataclass(frozen=True)
class GenerationResult:
    """Generated artifact locations and build provenance."""

    source_hash: str
    generator_version: str
    build_id: str
    files: Mapping[str, Path]


@dataclass(frozen=True)
class Axiom:
    """One TBox axiom; explicit entries keep their authored stable ID."""

    axiom_id: str
    kind: str
    subject: str
    object: str
    scope: str
    source: str
    rule_id: str
    derived: bool = False

    @property
    def key(self) -> tuple[str, str, str]:
        """Return the ``(subject, kind, object)`` identity used for duplicates."""
        return (self.subject, self.kind, self.object)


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


def _validate_meta_properties(meta: Mapping[str, Any]) -> None:
    for pid, spec in meta.items():
        _require(isinstance(spec, Mapping), f"properties.meta.{pid} must be an object")
        _require(isinstance(spec.get("type"), str) and bool(spec["type"]),
                 f"properties.meta.{pid} missing type")
        for key in ("required", "identity"):
            if key in spec:
                _require(isinstance(spec[key], bool), f"properties.meta.{pid}.{key} must be boolean")
        for key in ("enum_source", "format"):
            if key in spec:
                _require(isinstance(spec[key], str) and bool(spec[key]),
                         f"properties.meta.{pid}.{key} must be a non-empty string")
        if "min_length" in spec:
            _require(isinstance(spec["min_length"], int), f"properties.meta.{pid}.min_length must be integer")
        if "enum" in spec:
            _require(isinstance(spec["enum"], list) and bool(spec["enum"]),
                     f"properties.meta.{pid}.enum must be a non-empty array")
        if "items" in spec:
            _require(isinstance(spec["items"], str) and bool(spec["items"]),
                     f"properties.meta.{pid}.items must be a non-empty string")


def _validate_data_properties(data: Mapping[str, Any]) -> None:
    for pid, spec in data.items():
        _require(isinstance(spec, Mapping), f"properties.data.{pid} must be an object")
        _require(isinstance(spec.get("datatype"), str) and bool(spec["datatype"]),
                 f"properties.data.{pid} missing datatype")
        _require(isinstance(spec.get("label"), str) and bool(spec["label"]),
                 f"properties.data.{pid} missing label")
        for key in ("required", "multiple"):
            if key in spec:
                _require(isinstance(spec[key], bool), f"properties.data.{pid}.{key} must be boolean")
        if "enum" in spec:
            _require(isinstance(spec["enum"], list), f"properties.data.{pid}.enum must be array")
        if "constraints" in spec:
            _require(isinstance(spec["constraints"], Mapping), f"properties.data.{pid}.constraints must be object")


def _validate_relation_deferral(pid: str, deferral: Any) -> None:
    """Require an explicit, structured domain/range deferral marker."""
    _require(isinstance(deferral, Mapping),
             f"properties.relations.{pid} must define domain and range, or declare an explicit deferral")
    _require(set(deferral) == {"scope", "reason"},
             f"properties.relations.{pid}.deferral must declare exactly scope and reason")
    _require(deferral.get("scope") == "domain_range",
             f"properties.relations.{pid}.deferral.scope must be domain_range")
    _require(isinstance(deferral.get("reason"), str) and bool(deferral["reason"]),
             f"properties.relations.{pid}.deferral.reason must be a non-empty string")


def _relation_terms(relations: Mapping[str, Any]) -> dict[str, str]:
    """Return every declared property term mapped to its canonical local name."""
    terms: dict[str, str] = {}
    for pid, spec in relations.items():
        if not isinstance(pid, str) or not pid or not isinstance(spec, Mapping):
            continue
        verb = spec.get("verb")
        if not isinstance(verb, str) or not verb:
            continue
        terms.setdefault(pid, verb)
        terms.setdefault(verb, verb)
        reverse = spec.get("reverse")
        if isinstance(reverse, str) and reverse:
            terms.setdefault(reverse, reverse)
    return terms


def _validate_relation_properties(relations: Mapping[str, Any]) -> None:
    terms = _relation_terms(relations)
    for pid, spec in relations.items():
        _require(isinstance(spec, Mapping), f"properties.relations.{pid} must be an object")
        for key in ("verb", "reverse", "label", "description"):
            _require(isinstance(spec.get(key), str) and bool(spec[key]),
                     f"properties.relations.{pid} missing {key}")
        sub_property_of = spec.get("sub_property_of")
        if sub_property_of is not None:
            _require(isinstance(sub_property_of, str) and bool(sub_property_of),
                     f"properties.relations.{pid}.sub_property_of must be a non-empty string")
            _require(sub_property_of in terms,
                     f"properties.relations.{pid}.sub_property_of references unknown property: {sub_property_of}")
            _require(terms[sub_property_of] != spec["verb"],
                     f"properties.relations.{pid}.sub_property_of must not reference itself")
        defined = []
        for key in ("domain", "range"):
            value = spec.get(key)
            _require(value is None or isinstance(value, str),
                     f"properties.relations.{pid}.{key} must be a string or null")
            defined.append(isinstance(value, str) and bool(value))
        deferral = spec.get("deferral")
        if all(defined):
            _require(deferral is None,
                     f"properties.relations.{pid} must not declare deferral when domain and range are defined")
        else:
            _require(not any(defined),
                     f"properties.relations.{pid} must define both domain and range, or defer both")
            _validate_relation_deferral(pid, deferral)


def _validate_properties_v2(properties: Mapping[str, Any]) -> None:
    _require(isinstance(properties, Mapping), "properties must be an object")
    _require(set(properties) == {"meta", "data", "relations"},
             "properties must define exactly meta/data/relations")
    _require("verbs" not in properties, "properties.verbs is not supported by schema v2")
    for key in ("meta", "data", "relations"):
        _require(isinstance(properties[key], Mapping), f"properties.{key} must be an object")
    seen: dict[str, str] = {}
    for namespace in ("meta", "data", "relations"):
        for pid in properties[namespace]:
            _require(pid not in seen,
                     f"duplicate property id across namespaces: {pid} (in {namespace} and {seen.get(pid)})")
            seen[pid] = namespace
    _validate_meta_properties(properties["meta"])
    _validate_data_properties(properties["data"])
    _validate_relation_properties(properties["relations"])


def _validate_properties_legacy(properties: Mapping[str, Any]) -> None:
    _require(isinstance(properties, Mapping), "properties must be an object")
    verbs = properties.get("verbs", [])
    _require(isinstance(verbs, list) and bool(verbs), "properties.verbs is required")
    for item in verbs:
        _require(isinstance(item, Mapping), "property record must be an object")
        for key in ("verb", "reverse", "note"):
            _require(isinstance(item.get(key), str) and bool(item[key]), f"property record missing {key}")


def _validate_profile_common(
    schema: Mapping[str, Any],
    entity_profile: Mapping[str, Any],
    meta: Mapping[str, Any],
    required_fields: Any,
    hierarchy_fields: Any,
) -> None:
    """Validate profile rules shared by the 2.x and 1.x contracts."""
    _require(isinstance(entity_profile.get("nested_key"), str) and bool(entity_profile["nested_key"]),
             "profile nested key is required")
    required = {name for name in required_fields if meta[name].get("required") is True}
    _require(bool(required), "profile must declare required metadata fields")
    _require(meta.get("id", {}).get("identity") is True,
             "profile id must be the identity field")
    timestamp = meta.get("timestamp", {})
    _require(timestamp.get("timezone") == "required" and timestamp.get("naive") == "reject",
             "timestamp policy must require explicit timezone")
    hierarchy_spec = meta.get("hierarchy", {})
    expected_hierarchies = set(_hierarchy_values(schema))
    abstract_hierarchies = {
        item["hierarchy"] for item in schema["classes"]["types"] if item.get("abstract") is True
    }
    concrete_abstract_hierarchies = {
        hierarchy for hierarchy in expected_hierarchies
        if any(hierarchy.startswith(f"{abstract}-") for abstract in abstract_hierarchies)
    }
    _require(set(hierarchy_spec.get("abstract_values_excluded", [])) == abstract_hierarchies,
             "profile hierarchy must exclude every abstract class hierarchy")
    _require(set(hierarchy_spec.get("concrete_values_include", [])) == concrete_abstract_hierarchies,
             "profile hierarchy must include every concrete abstract-class hierarchy")
    _require(isinstance(hierarchy_fields, Mapping), "profile hierarchy fields must be an object")
    _require(set(hierarchy_fields) == expected_hierarchies,
             "profile hierarchy fields must match concrete entity hierarchies")


def _validate_profile_v2(schema: Mapping[str, Any]) -> None:
    """Validate the 2.x profile: it references property IDs and copies no field definition."""
    entity_profile = schema["profiles"]["entity"]
    _require("metadata_fields" not in entity_profile,
             "profile metadata_fields is removed in schema v2; use properties.meta")
    meta = schema["properties"]["meta"]
    fields = entity_profile.get("fields")
    _require(isinstance(fields, Mapping) and set(fields) == {"meta", "relations"},
             "profile fields must group meta/relations")
    _require(isinstance(fields["meta"], list) and bool(fields["meta"]),
             "profile fields.meta must be a non-empty array")
    _require(isinstance(fields["relations"], list),
             "profile fields.relations must be an array")
    for field_id in fields["meta"]:
        _require(field_id in meta, f"profile meta field references unknown property: {field_id}")
    relation_props = schema["properties"]["relations"]
    for relation_id in fields["relations"]:
        _require(relation_id in relation_props,
                 f"profile relation references unknown property: {relation_id}")
    _validate_profile_common(schema, entity_profile, meta, fields["meta"],
                             entity_profile.get("hierarchy_fields"))


def _validate_profile_legacy(schema: Mapping[str, Any]) -> None:
    """Validate the read-only 1.x profile that inlines its metadata field definitions."""
    entity_profile = schema["profiles"]["entity"]
    metadata_fields = entity_profile.get("metadata_fields")
    _require(isinstance(metadata_fields, Mapping), "profile metadata_fields is required")
    _validate_profile_common(schema, entity_profile, metadata_fields, metadata_fields,
                             entity_profile.get("fields"))


def _validate_schema_common(
    schema: Mapping[str, Any],
    *,
    top_level_keys: tuple[str, ...],
    expected_version: str,
    graph_iris: Mapping[str, str],
    validate_properties,
    validate_profile,
) -> None:
    """Validate schema semantics shared by current and legacy contracts."""
    _require(isinstance(schema, Mapping), "schema must be an object")
    missing = [key for key in top_level_keys if key not in schema]
    _require(not missing, "schema missing top-level keys: " + ", ".join(missing))
    _require(schema["version"] == expected_version,
             f"version must be {expected_version}")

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
        levels = item.get("levels")
        if levels is not None:
            _require(item.get("abstract") is True,
                     f"{item['hierarchy']} with levels must be abstract")
            _require(isinstance(levels, list) and bool(levels),
                     f"{item['hierarchy']} levels must be a non-empty array")
            declared = [level.get("level") for level in levels if isinstance(level, Mapping)]
            _require(declared == list(range(1, len(levels) + 1)),
                     f"{item['hierarchy']} levels must be consecutive starting at 1")
            _require(all(isinstance(level.get("layer"), str) and level["layer"] in layers
                         for level in levels),
                     f"{item['hierarchy']} levels must have valid layers")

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
    validate_profile(schema)

    identity = schema["identity"]
    for key in ("authority", "node_key"):
        _require(isinstance(identity.get(key), str) and bool(identity[key]),
                 f"identity.{key} is required")
    _require(isinstance(identity.get("scoped_hosts"), Mapping) and bool(identity["scoped_hosts"]),
             "identity.scoped_hosts is required")
    _require(all(isinstance(value, str) and bool(value) for value in identity["scoped_hosts"].values()),
             "identity scoped hosts must be strings")
    _require(schema["paths"].get("full_id_is_href") is False, "id must not be a href")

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


def _require_allowed_keys(spec: Mapping[str, Any], allowed: frozenset[str], path: str) -> None:
    for key in spec:
        _require(key in allowed, f"{path}: unexpected property {key}")


def _require_string_list(value: Any, path: str) -> None:
    _require(isinstance(value, list), f"{path} must be an array")
    for index, item in enumerate(value):
        _require(isinstance(item, str) and bool(item), f"{path}[{index}] must be a non-empty string")
    _require(len(set(value)) == len(value), f"{path} items must be unique")


def registered_class_ids(schema: Any) -> tuple[str, ...]:
    """Return every class ID the schema declares.

    Reads persisted schema facts only: ``classes.types`` hierarchies (with their
    concrete ``levels``) and any keyed class declaration.  No class ID is
    hardcoded here.
    """
    data = schema.data if isinstance(schema, Schema) else schema
    classes = data.get("classes") if isinstance(data, Mapping) else None
    if not isinstance(classes, Mapping):
        return ()
    ids: set[str] = set()
    types = classes.get("types")
    if isinstance(types, list):
        for item in types:
            if not isinstance(item, Mapping):
                continue
            hierarchy = item.get("hierarchy")
            if not isinstance(hierarchy, str) or not hierarchy:
                continue
            ids.add(hierarchy)
            type_name = item.get("type")
            if isinstance(type_name, str) and type_name:
                ids.add(type_name)
            levels = item.get("levels")
            if isinstance(levels, list):
                for level in levels:
                    if isinstance(level, Mapping) and isinstance(level.get("level"), int):
                        ids.add(f"{hierarchy}-L{level['level']}")
    for key, value in classes.items():
        if key in _CLASS_STRUCTURE_KEYS or not isinstance(value, Mapping) or not key:
            continue
        ids.add(str(key))
    return tuple(sorted(ids))


def resolve_domain_class(schema: Any, type_id: str) -> DomainClass | None:
    """Resolve a domain ``type`` class ID against a composed schema.

    Only ``ComposedSchema`` carries a domain source.  A plain meta schema has no
    domain classes, so resolution returns ``None`` rather than inventing a
    class from a label or path.
    """
    domain = getattr(schema, "domain", None)
    namespaces = getattr(schema, "namespaces", None)
    if not isinstance(domain, Schema) or not isinstance(namespaces, Mapping):
        return None
    domain_data = domain.data
    classes = domain_data.get("classes") if isinstance(domain_data, Mapping) else None
    if not isinstance(classes, Mapping):
        return None
    spec = classes.get(type_id)
    if not isinstance(spec, Mapping):
        return None
    hierarchy = spec.get("hierarchy")
    if not isinstance(hierarchy, str) or not hierarchy:
        return None
    meta_namespace = namespaces.get("meta")
    if isinstance(meta_namespace, Mapping):
        meta_base = meta_namespace.get("ontology")
    else:
        meta_base = None
    domain_base = namespaces.get("domain")
    if not isinstance(meta_base, str) or not isinstance(domain_base, str):
        return None
    label = spec.get("label") if isinstance(spec.get("label"), str) else None
    return DomainClass(
        class_id=type_id,
        domain_class=f"{domain_base}{type_id}",
        meta_class=f"{meta_base}{hierarchy}",
        hierarchy=hierarchy,
        label=label,
    )


@lru_cache(maxsize=1)
def _persisted_meta_schema() -> Mapping[str, Any]:
    try:
        data = loader.default_schema_data()
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load meta ontology schema {DEFAULT_SCHEMA_PATH}: {exc}") from exc
    _require(isinstance(data, Mapping), "meta ontology schema root must be an object")
    return data


def meta_class_ids() -> tuple[str, ...]:
    """Return the class IDs registered by the persisted meta ontology schema."""
    return registered_class_ids(_persisted_meta_schema())


def validate_behaviors(
    schema: Any,
    *,
    scope: str = "meta",
    meta_classes: Iterable[str] | None = None,
) -> None:
    """Validate the declarative ``behaviors`` model.

    ``scope`` selects the ontology layer: a ``domain`` schema must not attach a
    business behavior to a meta ontology class.  Meta class status is derived
    from the persisted meta schema, never from a hardcoded class list.
    """
    data = schema.data if isinstance(schema, Schema) else schema
    _require(isinstance(data, Mapping), "schema must be an object")
    _require(scope in BEHAVIOR_SCOPES, f"unsupported behavior scope: {scope}")
    behaviors = data.get("behaviors")
    _require(isinstance(behaviors, Mapping), "behaviors must be an object")
    class_ids = set(registered_class_ids(data))
    meta_ids = set(meta_classes) if meta_classes is not None else set(meta_class_ids())

    for behavior_id, spec in behaviors.items():
        path = f"behaviors.{behavior_id}"
        _require(isinstance(behavior_id, str) and bool(behavior_id),
                 f"{path}: behavior id must be a non-empty string")
        _require(isinstance(spec, Mapping), f"{path} must be an object")
        _require_allowed_keys(spec, BEHAVIOR_ALLOWED_KEYS, path)
        for key in BEHAVIOR_REQUIRED_KEYS:
            _require(key in spec, f"{path}: missing required property {key}")
            _require(isinstance(spec[key], str) and bool(spec[key]),
                     f"{path}.{key} must be a non-empty string")
        for key in BEHAVIOR_STRING_LIST_KEYS:
            if key in spec:
                _require_string_list(spec[key], f"{path}.{key}")
        for key in BEHAVIOR_OPTIONAL_STRING_KEYS:
            if key in spec:
                _require(isinstance(spec[key], str) and bool(spec[key]),
                         f"{path}.{key} must be a non-empty string")

        states = spec.get("states", {})
        _require(isinstance(states, Mapping), f"{path}.states must be an object")
        for state_id, state in states.items():
            state_path = f"{path}.states.{state_id}"
            _require(isinstance(state_id, str) and bool(state_id),
                     f"{state_path}: state id must be a non-empty string")
            _require(isinstance(state, Mapping), f"{state_path} must be an object")
            _require_allowed_keys(state, BEHAVIOR_STATE_ALLOWED_KEYS, state_path)
            for key in BEHAVIOR_STATE_REQUIRED_KEYS:
                _require(key in state, f"{state_path}: missing required property {key}")
                _require(isinstance(state[key], str) and bool(state[key]),
                         f"{state_path}.{key} must be a non-empty string")
            for key in ("initial", "final"):
                if key in state:
                    _require(isinstance(state[key], bool), f"{state_path}.{key} must be boolean")
            if "invariants" in state:
                _require_string_list(state["invariants"], f"{state_path}.invariants")

        transitions = spec.get("transitions", {})
        _require(isinstance(transitions, Mapping), f"{path}.transitions must be an object")
        for transition_id, transition in transitions.items():
            transition_path = f"{path}.transitions.{transition_id}"
            _require(isinstance(transition_id, str) and bool(transition_id),
                     f"{transition_path}: transition id must be a non-empty string")
            _require(isinstance(transition, Mapping), f"{transition_path} must be an object")
            _require_allowed_keys(transition, BEHAVIOR_TRANSITION_ALLOWED_KEYS, transition_path)
            for key in BEHAVIOR_TRANSITION_REQUIRED_KEYS:
                _require(key in transition, f"{transition_path}: missing required property {key}")
                _require(isinstance(transition[key], str) and bool(transition[key]),
                         f"{transition_path}.{key} must be a non-empty string")
                _require(transition[key] in states,
                         f"{transition_path}.{key} references unknown state: {transition[key]}")
            if "event" in transition:
                _require(isinstance(transition["event"], str) and bool(transition["event"]),
                         f"{transition_path}.event must be a non-empty string")
            for key in BEHAVIOR_TRANSITION_STRING_LIST_KEYS:
                if key in transition:
                    _require_string_list(transition[key], f"{transition_path}.{key}")

        owner_class = spec["owner_class"]
        _require(owner_class in class_ids,
                 f"{path}.owner_class references unknown class: {owner_class}")
        if scope == "domain":
            _require(owner_class not in meta_ids,
                     f"{path}.owner_class must not be a meta ontology class in domain scope: {owner_class}")


def _schema_data(schema: Any) -> Mapping[str, Any]:
    """Return the raw schema mapping behind a ``Schema`` or plain mapping."""
    data = schema.data if isinstance(schema, Schema) else schema
    _require(isinstance(data, Mapping), "schema must be an object")
    return data


def _declared_property_terms(data: Mapping[str, Any]) -> dict[str, str]:
    properties = data.get("properties")
    relations = properties.get("relations") if isinstance(properties, Mapping) else None
    return _relation_terms(relations) if isinstance(relations, Mapping) else {}


def _abox_prefix(data: Mapping[str, Any]) -> str:
    namespace = data.get("namespace")
    template = namespace.get("entity_iri_template") if isinstance(namespace, Mapping) else None
    if not isinstance(template, str) or not template:
        return ""
    return template.split("{", 1)[0]


def _is_abox_term(data: Mapping[str, Any], term: str) -> bool:
    """Report whether a term names an ABox node instead of a TBox term."""
    prefix = _abox_prefix(data)
    if prefix and term.startswith(prefix):
        return True
    return term.startswith("urn:") or "/" in term


def axiom_id(kind: str, subject: str, object: str, scope: str) -> str:
    """Return the deterministic ID of one axiom statement."""
    parts = (scope, kind, subject, object)
    slug = "-".join(_AXIOM_ID_SLUG.sub("-", part).strip("-").lower() for part in parts)
    digest = hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()[:8]
    return f"ax-{slug}-{digest}"


def _derived_axiom(kind: str, subject: str, object: str, scope: str, source: str, rule_id: str) -> Axiom:
    return Axiom(
        axiom_id=axiom_id(kind, subject, object, scope),
        kind=kind,
        subject=subject,
        object=object,
        scope=scope,
        source=source,
        rule_id=rule_id,
        derived=True,
    )


def derive_axioms(schema: Any, *, scope: str = "meta") -> tuple[Axiom, ...]:
    """Derive every TBox axiom the schema structures already imply.

    ``classes`` yields ``subClassOf`` for concrete abstract-class levels;
    ``properties.relations`` yields ``inverseOf`` for every verb/reverse pair,
    ``domain``/``range`` for declared endpoints, and ``subPropertyOf`` for a
    declared ``sub_property_of`` hierarchy.  ``relations`` and ``cardinality``
    carry edge and cardinality constraints, not TBox statements of the eight
    allowed kinds, so they never derive an axiom here.
    """
    data = _schema_data(schema)
    _require(scope in AXIOM_SCOPES, f"unsupported axiom scope: {scope}")
    terms = _declared_property_terms(data)
    derived: list[Axiom] = []

    classes = data.get("classes")
    _require(isinstance(classes, Mapping), "classes must be an object")
    types = classes.get("types")
    if scope == "domain" and types is None:
        types = []
    _require(isinstance(types, list), "classes.types must be an array")
    for item in sorted((entry for entry in types if isinstance(entry, Mapping)),
                       key=lambda entry: str(entry.get("hierarchy", ""))):
        hierarchy = item.get("hierarchy")
        levels = item.get("levels")
        if not isinstance(hierarchy, str) or not hierarchy or not isinstance(levels, list):
            continue
        for level in levels:
            if not isinstance(level, Mapping) or not isinstance(level.get("level"), int):
                continue
            derived.append(_derived_axiom(
                "subClassOf", f"{hierarchy}-L{level['level']}", hierarchy, scope,
                "classes.types", "derive.classes.levels.subClassOf",
            ))

    properties = data.get("properties")
    relations = properties.get("relations") if isinstance(properties, Mapping) else None
    _require(isinstance(relations, Mapping), "properties.relations must be an object")
    for pid in sorted(relations):
        spec = relations[pid]
        if not isinstance(spec, Mapping):
            continue
        verb = spec.get("verb")
        reverse = spec.get("reverse")
        if not isinstance(verb, str) or not verb or not isinstance(reverse, str) or not reverse:
            continue
        derived.append(_derived_axiom(
            "inverseOf", verb, reverse, scope,
            "properties.relations", "derive.properties.relations.inverseOf",
        ))
        for key in AXIOM_PROPERTY_CLASS_KINDS:
            value = spec.get(key)
            if isinstance(value, str) and value:
                derived.append(_derived_axiom(
                    key, verb, value, scope,
                    "properties.relations", f"derive.properties.relations.{key}",
                ))
        sub_property_of = spec.get("sub_property_of")
        if isinstance(sub_property_of, str) and sub_property_of:
            _require(sub_property_of in terms,
                     f"properties.relations.{pid}.sub_property_of references unknown property: {sub_property_of}")
            derived.append(_derived_axiom(
                "subPropertyOf", verb, terms[sub_property_of], scope,
                "properties.relations", "derive.properties.relations.subPropertyOf",
            ))

    return tuple(sorted(derived, key=lambda axiom: (axiom.kind, axiom.subject, axiom.object, axiom.axiom_id)))


def explicit_axioms(schema: Any) -> tuple[Axiom, ...]:
    """Return the authored ``axioms`` entries with canonical property terms."""
    data = _schema_data(schema)
    terms = _declared_property_terms(data)
    axioms = data.get("axioms")
    _require(isinstance(axioms, Mapping), "axioms must be an object")
    values = []
    for key, spec in axioms.items():
        _require(isinstance(spec, Mapping), f"axioms.{key} must be an object")
        values.append(Axiom(
            axiom_id=str(key),
            kind=str(spec.get("kind")),
            subject=terms.get(str(spec.get("subject")), str(spec.get("subject"))),
            object=terms.get(str(spec.get("object")), str(spec.get("object"))),
            scope=str(spec.get("scope")),
            source=str(spec.get("source")),
            rule_id=str(spec.get("rule_id")),
            derived=False,
        ))
    return tuple(sorted(values, key=lambda axiom: axiom.axiom_id))


def _declared_relation_usages(data: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """Return ``(section, verb)`` pairs used by ``relations`` and ``cardinality``."""
    usages: list[tuple[str, str]] = []
    relations = data.get("relations")
    if isinstance(relations, Mapping):
        allowed = relations.get("allowed_edges")
        if isinstance(allowed, Mapping):
            for verb in allowed:
                if isinstance(verb, str) and verb:
                    usages.append(("relations.allowed_edges", verb))
        for key in ("forbidden_edges", "cross_layer_backwrite", "cross_layer_oneside"):
            entries = relations.get(key)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, Mapping) and isinstance(entry.get("verb"), str) and entry["verb"]:
                        usages.append((f"relations.{key}", entry["verb"]))
    cardinality = data.get("cardinality")
    if isinstance(cardinality, Mapping):
        for key in ("one_to_one", "many_to_one", "one_to_many", "exactly_one"):
            entries = cardinality.get(key)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, Mapping) and isinstance(entry.get("verb"), str) and entry["verb"]:
                        usages.append((f"cardinality.{key}", entry["verb"]))
    return tuple(usages)


def validate_axioms(
    schema: Any,
    *,
    scope: str = "meta",
    meta_classes: Iterable[str] | None = None,
) -> None:
    """Validate the declarative ``axioms`` model and its derived counterpart.

    ``scope`` selects the ontology layer: a ``domain`` schema must not state an
    axiom over a meta ontology class.  Meta class status is derived from the
    persisted meta schema, never from a hardcoded class list.
    """
    data = _schema_data(schema)
    _require(scope in AXIOM_SCOPES, f"unsupported axiom scope: {scope}")
    axioms = data.get("axioms")
    _require(isinstance(axioms, Mapping), "axioms must be an object")

    class_terms = frozenset(registered_class_ids(data))
    property_terms = _declared_property_terms(data)
    meta_ids = set(meta_classes) if meta_classes is not None else set(meta_class_ids())

    derived = derive_axioms(data, scope=scope)
    for axiom in derived:
        for field, term in (("subject", axiom.subject), ("object", axiom.object)):
            _require(not _is_abox_term(data, term),
                     f"derived axiom {axiom.axiom_id}.{field} must be a TBox term, not an ABox entity: {term}")
        if axiom.kind in AXIOM_CLASS_KINDS:
            _require(axiom.subject in class_terms,
                     f"derived axiom {axiom.axiom_id}.subject references unknown class: {axiom.subject}")
            _require(axiom.object in class_terms,
                     f"derived axiom {axiom.axiom_id}.object references unknown class: {axiom.object}")
        elif axiom.kind in AXIOM_PROPERTY_KINDS:
            _require(axiom.subject in property_terms,
                     f"derived axiom {axiom.axiom_id}.subject references unknown property: {axiom.subject}")
            _require(axiom.object in property_terms,
                     f"derived axiom {axiom.axiom_id}.object references unknown property: {axiom.object}")
        else:
            _require(axiom.subject in property_terms,
                     f"derived axiom {axiom.axiom_id}.subject references unknown property: {axiom.subject}")
            _require(axiom.object in class_terms,
                     f"derived axiom {axiom.axiom_id}.object references unknown class: {axiom.object}")
    derived_keys = {axiom.key for axiom in derived}

    for section, verb in _declared_relation_usages(data):
        _require(verb in property_terms,
                 f"{section} references an undeclared relation property: {verb}")

    seen: dict[tuple[str, str, str], str] = {}
    for key, spec in axioms.items():
        path = f"axioms.{key}"
        _require(isinstance(key, str) and bool(key), f"{path}: axiom id must be a non-empty string")
        _require(isinstance(spec, Mapping), f"{path} must be an object")
        _require_allowed_keys(spec, AXIOM_ALLOWED_KEYS, path)
        for name in AXIOM_REQUIRED_KEYS:
            _require(name in spec, f"{path}: missing required property {name}")
            _require(isinstance(spec[name], str) and bool(spec[name]),
                     f"{path}.{name} must be a non-empty string")
        kind = spec["kind"]
        _require(kind in AXIOM_KINDS, f"{path}.kind must be one of {', '.join(AXIOM_KINDS)}")
        _require(spec["scope"] in AXIOM_SCOPES, f"{path}.scope must be one of {', '.join(AXIOM_SCOPES)}")
        _require(spec["scope"] == scope,
                 f"{path}.scope must match the validated ontology scope: {scope}")
        for field in ("subject", "object"):
            term = spec[field]
            _require(not _is_abox_term(data, term),
                     f"{path}.{field} must be a TBox term, not an ABox entity: {term}")
            if scope == "domain":
                _require(term not in meta_ids,
                         f"{path}.{field} must not be a meta ontology class in domain scope: {term}")
        if kind in AXIOM_CLASS_KINDS:
            for field in ("subject", "object"):
                _require(spec[field] in class_terms,
                         f"{path}.{field} references unknown class: {spec[field]}")
            subject, obj = spec["subject"], spec["object"]
        elif kind in AXIOM_PROPERTY_KINDS:
            for field in ("subject", "object"):
                _require(spec[field] in property_terms,
                         f"{path}.{field} references unknown property: {spec[field]}")
            subject, obj = property_terms[spec["subject"]], property_terms[spec["object"]]
        else:
            _require(spec["subject"] in property_terms,
                     f"{path}.subject references unknown property: {spec['subject']}")
            _require(spec["object"] in class_terms,
                     f"{path}.object references unknown class: {spec['object']}")
            subject, obj = property_terms[spec["subject"]], spec["object"]
        statement = (subject, kind, obj)
        _require(statement not in derived_keys,
                 f"{path} duplicates a derived axiom: {statement}")
        _require(statement not in seen,
                 f"{path} duplicates axiom {seen.get(statement)}: {statement}")
        seen[statement] = key


def axiom_triples(schema: Any, *, scope: str = "meta") -> list[tuple]:
    """Project explicit and derived axioms into TBox triples.

    Projection is fail-closed: the axiom model is validated first, so a raw
    mapping that bypassed ``load_schema`` cannot project an illegal axiom.
    """
    data = _schema_data(schema)
    validate_axioms(data, scope=scope)
    axioms = explicit_axioms(data) + derive_axioms(data, scope=scope)
    if not axioms:
        return []
    namespace = str(data["namespace"]["ontology"])
    ak = Namespace(namespace)
    terms = _declared_property_terms(data)
    triples: list[tuple] = [(ak.Axiom, RDF.type, RDFS.Class)]
    for axiom in axioms:
        subject = ak[terms.get(axiom.subject, axiom.subject)]
        obj = ak[terms.get(axiom.object, axiom.object)]
        node = URIRef(f"{namespace}axiom/{axiom.axiom_id}")
        triples.extend([
            (node, RDF.type, ak.Axiom),
            (node, ak.axiomId, Literal(axiom.axiom_id)),
            (node, ak.kind, Literal(axiom.kind)),
            (node, ak.subject, subject),
            (node, ak.object, obj),
            (node, ak.scope, Literal(axiom.scope)),
            (node, ak.source, Literal(axiom.source)),
            (node, ak.ruleId, Literal(axiom.rule_id)),
            (node, ak.derived, Literal(axiom.derived)),
            (subject, AXIOM_PREDICATES[axiom.kind], obj),
        ])
    return triples


def validate_schema(schema: Mapping[str, Any]) -> None:
    """Validate a 2.x schema contract without external JSON Schema dependencies."""
    _validate_schema_common(
        schema,
        top_level_keys=TOP_LEVEL_KEYS,
        expected_version="2.0.0",
        graph_iris=GRAPH_IRIS,
        validate_properties=_validate_properties_v2,
        validate_profile=_validate_profile_v2,
    )
    ontology_id = schema["ontology_id"]
    _require(isinstance(ontology_id, str) and bool(ontology_id),
             "ontology_id must be a non-empty string")
    _require(schema["extends"] is None, "meta ontology extends must be null")
    _require(isinstance(schema["constraints"], Mapping), "constraints must be an object")
    _require(isinstance(schema["axioms"], Mapping), "axioms must be an object")
    validate_axioms(schema)
    validate_behaviors(schema)


def validate_legacy_schema(schema: Mapping[str, Any]) -> None:
    """Validate the read-only 1.x schema contract."""
    _validate_schema_common(
        schema,
        top_level_keys=LEGACY_TOP_LEVEL_KEYS,
        expected_version="1.0.0",
        graph_iris=LEGACY_GRAPH_IRIS,
        validate_properties=_validate_properties_legacy,
        validate_profile=_validate_profile_legacy,
    )


def _load_validated_schema(path: Path, validator) -> Schema:
    path = Path(path)
    try:
        data = loader.default_schema_data() if path == DEFAULT_SCHEMA_PATH else json.loads(path.read_text(encoding="utf-8"))
        meta_path = _meta_schema_path(path)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load schema {path}: {exc}") from exc
    _require(isinstance(data, Mapping), "schema root must be an object")
    _require(isinstance(meta, Mapping), "schema meta-schema root must be an object")
    _check_schema_tree(meta)
    expected = meta.get("properties", {}).get("version", {}).get("const")
    if expected is not None and data.get("version") != expected:
        raise ValueError(f"模型版本不兼容，当前工具要求 {expected}")
    _validate_json_instance(data, meta, meta)

    validator(data)
    return Schema(data=data, path=path)


def load_schema(path: Path) -> Schema:
    """Load, meta-schema validate, and semantically validate a 2.x schema."""
    return _load_validated_schema(path, validate_schema)


def load_legacy_schema(path: Path) -> Schema:
    """Load a 1.x schema through the explicit read-only compatibility path."""
    return _load_validated_schema(path, validate_legacy_schema)


_AGENT_DIR_COMPONENT = re.compile(r"^[^/\\]+$")


def _validate_agent_dir(agent_dir: str) -> None:
    """Fail closed unless ``agent_dir`` is a single relative path component.

    Only a non-empty tree name such as ``agent`` or ``.agents`` is accepted.
    Absolute paths, ``.``, ``..`` and any path separator are rejected so the
    loader can never silently scan the wrong ontology tree.
    """
    if not isinstance(agent_dir, str) or not agent_dir:
        raise ConfigError("agent_dir must be a non-empty string")
    if _AGENT_DIR_COMPONENT.search(agent_dir) is None:
        raise ConfigError("agent_dir must be a single path component without separators")
    if agent_dir in {".", ".."}:
        raise ConfigError("agent_dir must not be '.' or '..'")
    if Path(agent_dir).is_absolute():
        raise ConfigError("agent_dir must be a relative path component")


def _meta_ontology_path(agent_root: Path, agent_dir: str) -> Path:
    """Resolve the meta ontology source from the agent tree root and dir name.

    ``agent_dir`` is the tree name (e.g. ``agent`` or ``.agents``); the root is
    ``AGENT_ROOT``.  The two are joined so a wrong ``agent_dir`` yields an
    explicit path error instead of silently scanning a sibling tree.

    真源按 DESIGN 落在 ``modules/knowledge/ontology/model/schemas/schema.json``。
    """
    _validate_agent_dir(agent_dir)
    return (
        Path(agent_root)
        / agent_dir
        / "modules"
        / "knowledge"
        / "ontology"
        / "model"
        / "schemas"
        / "schema.json"
    )


def _domain_ontology_path(doc_dir: Path) -> Path:
    """Resolve a repository's domain ontology source under its ``DOC_DIR``."""
    return Path(doc_dir) / "ontology" / "schema.json"


def load_meta_schema(agent_root: Path, agent_dir: str) -> Schema:
    """Load and fully validate the meta ontology schema.

    The meta ontology lives at ``agent/modules/knowledge/ontology/model/schemas/schema.json``
    and carries the machine semantic rules.  A missing or invalid file is a
    configuration error and fails closed (exit code 3 semantics in the CLI).
    """
    path = _meta_ontology_path(agent_root, agent_dir)
    if not path.is_file():
        raise ConfigError(f"meta ontology schema not found: {path}")
    return load_schema(path)


def load_domain_schema(doc_dir: Path) -> Schema | None:
    """Load a repository's domain schema, or ``None`` when it is absent.

    A missing domain schema is a valid state, not an error: the caller converts
    ``None`` into ``NOT_RUN`` with ``schema init`` guidance and must not
    auto-create an empty schema.  The domain document is a partial ``extends``
    declaration; composition and conflict checks run in ``compose_schemas``, so
    this loader only parses the JSON and confirms the root is an object.
    """
    path = _domain_ontology_path(doc_dir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load domain schema {path}: {exc}") from exc
    _require(isinstance(data, Mapping), "domain schema root must be an object")
    return Schema(data=data, path=path)


def domain_schema_report(doc_dir: Path) -> ValidationReport:
    """Return the caller-facing validation status for a repository's domain schema.

    A missing ``{DOC_DIR}/ontology/schema.json`` converts the loader's ``None``
    into ``NOT_RUN`` (exit code 2) with ``schema init`` guidance; a present
    document reports ``PASS``.  This never auto-creates an empty domain schema.
    """
    if load_domain_schema(doc_dir) is None:
        path = _domain_ontology_path(doc_dir)
        return ValidationReport(
            ValidationStatus.NOT_RUN,
            (f"domain schema not found: {path}; run `schema init` to create it",),
        )
    return ValidationReport(ValidationStatus.PASS, ())


def default_schema_data() -> Mapping[str, Any]:
    """Load the repository schema policy for low-level callers without a policy."""
    return loader.default_schema_data()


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


def properties_meta(schema: Any) -> Mapping[str, Any]:
    """Return the ``properties.meta`` map from a validated schema."""
    data = schema.data if isinstance(schema, Schema) else schema
    return data["properties"]["meta"]


def properties_data(schema: Any) -> Mapping[str, Any]:
    """Return the ``properties.data`` map from a validated schema."""
    data = schema.data if isinstance(schema, Schema) else schema
    return data["properties"]["data"]


def properties_relations(schema: Any) -> Mapping[str, Any]:
    """Return the ``properties.relations`` map from a validated schema."""
    data = schema.data if isinstance(schema, Schema) else schema
    return data["properties"]["relations"]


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
    for namespace, prefix in ((RDF, "rdf"), (RDFS, "rdfs"), (OWL, "owl"), (ak, "ak"), (XSD, "xsd")):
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

    for item in schema["properties"]["relations"].values():
        prop = ak[item["verb"]]
        graph.add((prop, RDF.type, RDF.Property))
        graph.add((prop, ak.reverse, ak[item["reverse"]]))
        graph.add((prop, RDFS.comment, Literal(item["description"], lang="zh")))

    # 公理是 TBox：显式与派生公理都在此单点投影，生成器与运行时 ontology 图共用。
    for triple in axiom_triples(schema):
        graph.add(triple)
    return graph


def _owner_targets(graph, prop, targets, ak, sh, level_pattern=None):
    """One owner type per value. Deep BSD classes need no predeclared vocabulary."""
    alternatives = []
    for target in targets:
        choice = BNode()
        alternatives.append(choice)
        if target == "BSD" and level_pattern:
            # Entities also carry ak:Entity. Require at least one matching rdf:type IRI.
            types, valid_type = BNode(), BNode()
            graph.add((choice, sh.property, types))
            graph.add((types, sh.path, RDF.type))
            graph.add((types, sh.qualifiedValueShape, valid_type))
            graph.add((types, sh.qualifiedMinCount, Literal(1)))
            graph.add((valid_type, sh.nodeKind, sh.IRI))
            pattern = "^" + re.escape(str(ak)) + level_pattern.removeprefix("^")
            graph.add((valid_type, sh.pattern, Literal(pattern)))
        else:
            graph.add((choice, sh["class"], ak[target]))
    head = BNode()
    Collection(graph, head, alternatives)
    graph.add((prop, sh["or"], head))


def _build_shapes(schema: Mapping[str, Any]) -> Graph:
    ak = Namespace(schema["namespace"]["ontology"])
    sh = Namespace(schema["namespace"]["shacl"])
    graph = Graph()
    for namespace, prefix in ((RDF, "rdf"), (RDFS, "rdfs"), (ak, "ak"), (sh, "sh"), (XSD, "xsd")):
        graph.bind(prefix, namespace)

    for hierarchy, spec in schema["profiles"]["entity"]["hierarchy_fields"].items():
        shape = ak[hierarchy + "Shape"]
        graph.add((shape, RDF.type, sh.NodeShape))
        graph.add((shape, sh.targetClass, ak[hierarchy]))
        graph.add((shape, RDFS.label, Literal(hierarchy, lang="zh")))

        owner = schema["constraints"].get("ec_owner", {})
        owner_field = owner.get("verb") if hierarchy == "EC" else None
        reverse_owner = hierarchy.split("-")[0] in owner.get("targets", ())
        reverse_targets = []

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
            if field == owner_field:
                if required:
                    _owner_targets(graph, property_shape, owner["targets"], ak, sh,
                                   schema["constraints"]["bsd_hierarchy"]["level_pattern"])
                    if owner.get("unique"):
                        graph.add((property_shape, sh.maxCount, Literal(1)))
            elif target and reverse_owner and field == "mapped_by":
                reverse_targets.append(target)
            elif target:
                graph.add((property_shape, sh["class"], ak[target]))
            graph.add((shape, sh.property, property_shape))

        for field in spec.get("required", []):
            add_property(field, True)
        for field in spec.get("optional", []):
            add_property(field, False)
        if reverse_targets:
            reverse = URIRef(f"{shape}#mapped_by")
            if len(reverse_targets) == 1:
                graph.add((reverse, sh["class"], ak[reverse_targets[0]]))
            else:
                _owner_targets(graph, reverse, reverse_targets, ak, sh)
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
    for hierarchy in schema["profiles"]["entity"]["hierarchy_fields"]:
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
    descriptors = schema["properties"]["meta"]
    properties: dict[str, Any] = {}
    required: list[str] = []
    for name in entity["fields"]["meta"]:
        spec = descriptors[name]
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
            values = _hierarchy_values(schema)
            pattern = schema["constraints"].get("bsd_hierarchy", {}).get("level_pattern")
            if pattern:
                prop["anyOf"] = [{"enum": values}, {"pattern": pattern}]
            else:
                prop["enum"] = values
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
        "description": "Generated from agent/modules/knowledge/ontology/model/schemas/schema.json; non-authoritative.",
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
