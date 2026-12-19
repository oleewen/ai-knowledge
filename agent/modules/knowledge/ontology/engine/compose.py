"""Compose a domain ontology with its pinned meta ontology."""
from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from modules.knowledge.ontology.engine.schema import (
    Schema,
    registered_class_ids,
    schema_source_hash,
    validate_axioms,
    validate_behaviors,
)
from modules.knowledge.ontology.model.status import ValidationReport, ValidationStatus

_PROPERTY_GROUPS = ("meta", "data", "relations")
_DOMAIN_REQUIRED_KEYS = frozenset({
    "version",
    "ontology_id",
    "namespace",
    "extends",
    "classes",
    "properties",
    "relations",
    "constraints",
    "cardinality",
    "profiles",
    "behaviors",
    "axioms",
    "build",
})
_DOMAIN_ALLOWED_KEYS = _DOMAIN_REQUIRED_KEYS


@dataclass(frozen=True)
class ComposedSchema(Schema):
    """One deterministic meta + domain ontology view.

    Source schemas remain available through ``meta`` and ``domain``.  The
    ``classes``/``properties``/``relations``/``behaviors``/``axioms`` maps are
    merged copies, so callers can consume one view without mutating either
    source schema.
    """

    meta: Schema
    domain: Schema
    namespaces: Mapping[str, Any]
    classes: Mapping[str, Any]
    properties: Mapping[str, Any]
    relations: Mapping[str, Any]
    behaviors: Mapping[str, Any]
    axioms: Mapping[str, Any]
    constraints: Mapping[str, Any]
    meta_source_hash: str
    domain_source_hash: str
    source_hash: str


class CompositionError(ValueError):
    """Raised when an invalid extension cannot be composed."""

    def __init__(self, report: ValidationReport):
        self.report = report
        super().__init__("; ".join(report.messages) or "ontology composition failed")


def _data(schema: Schema | Mapping[str, Any]) -> Mapping[str, Any]:
    return schema.data if isinstance(schema, Schema) else schema


def _mapping(value: Any, path: str, errors: list[str]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        errors.append(f"{path} must be an object")
        return {}
    return value


def _string(value: Any, path: str, errors: list[str]) -> str | None:
    if not isinstance(value, str) or not value:
        errors.append(f"{path} must be a non-empty string")
        return None
    return value


def _schema_bytes_hash(schema: Schema) -> str:
    if schema.path.is_file():
        return hashlib.sha256(schema.path.read_bytes()).hexdigest()
    payload = json.dumps(schema.data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _combined_hash(meta_hash: str, domain_hash: str, domain_namespace: str) -> str:
    payload = "\0".join((meta_hash, domain_hash, domain_namespace)).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _meta_class_reference(meta: Schema, value: str) -> str | None:
    namespace = str(meta["namespace"]["ontology"])
    if value.startswith(namespace):
        return value[len(namespace):]
    if value.startswith("meta:"):
        return value[len("meta:"):]
    return None


def _same_meta_class(meta: Schema, hierarchy: str, reference: str) -> bool:
    return _meta_class_reference(meta, reference) == hierarchy


def _namespace_overlap(meta: Schema, domain_namespace: str) -> bool:
    for meta_namespace in meta["namespace"].values():
        if not isinstance(meta_namespace, str) or not meta_namespace:
            continue
        if (
            domain_namespace == meta_namespace
            or domain_namespace.startswith(meta_namespace)
            or meta_namespace.startswith(domain_namespace)
        ):
            return True
    return False


def _merge_mapping(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    path: str,
    errors: list[str],
) -> dict[str, Any]:
    merged = copy.deepcopy(dict(left))
    for key in sorted(right):
        if key in left:
            errors.append(f"{path}.{key} duplicates a meta ontology entry")
            continue
        merged[key] = copy.deepcopy(right[key])
    return merged


def _merge_properties(
    meta: Mapping[str, Any],
    domain: Mapping[str, Any],
    errors: list[str],
) -> dict[str, Any]:
    merged = copy.deepcopy(dict(meta))
    for group in _PROPERTY_GROUPS:
        left = meta.get(group, {})
        right = domain.get(group, {})
        if not isinstance(left, Mapping):
            errors.append(f"meta.properties.{group} must be an object")
            left = {}
        if not isinstance(right, Mapping):
            errors.append(f"domain.properties.{group} must be an object")
            right = {}
        merged[group] = _merge_mapping(left, right, f"properties.{group}", errors)
    return merged


def _validate_domain_classes(
    meta: Schema,
    domain_data: Mapping[str, Any],
    errors: list[str],
) -> set[str]:
    if "classes" not in domain_data:
        errors.append("domain.classes must be an object")
        domain_classes: Mapping[str, Any] = {}
    else:
        domain_classes = _mapping(domain_data.get("classes"), "domain.classes", errors)
    meta_ids = set(registered_class_ids(meta))
    for class_id in sorted(domain_classes):
        path = f"classes.{class_id}"
        if class_id in meta_ids:
            errors.append(f"{path} duplicates a meta ontology class")
        spec = _mapping(domain_classes[class_id], path, errors)
        hierarchy = _string(spec.get("hierarchy"), f"{path}.hierarchy", errors)
        sub_class_of = _string(spec.get("subClassOf"), f"{path}.subClassOf", errors)
        if hierarchy is not None and hierarchy not in meta_ids:
            errors.append(f"{path}.hierarchy is not registered by the meta ontology: {hierarchy}")
        if hierarchy is not None and sub_class_of is not None and not _same_meta_class(meta, hierarchy, sub_class_of):
            errors.append(
                f"{path}.subClassOf must resolve to the meta ontology class {hierarchy}: {sub_class_of}"
            )
    return set(domain_classes)


def _validate_property_ids(
    domain_data: Mapping[str, Any],
    errors: list[str],
) -> None:
    properties = _mapping(domain_data.get("properties", {}), "domain.properties", errors)
    seen: dict[str, str] = {}
    for group in _PROPERTY_GROUPS:
        values = _mapping(properties.get(group, {}), f"domain.properties.{group}", errors)
        for property_id in sorted(values):
            _mapping(values[property_id], f"properties.{group}.{property_id}", errors)
            previous = seen.get(property_id)
            if previous is not None:
                errors.append(
                    f"properties.{group}.{property_id} duplicates property declared in {previous}"
                )
            else:
                seen[property_id] = group


def _validate_nested_terms(domain: Schema, meta_ids: set[str], errors: list[str]) -> None:
    data = _data(domain)
    behaviors = data.get("behaviors") if isinstance(data.get("behaviors"), Mapping) else {}
    for behavior_id, spec in behaviors.items():
        owner_class = spec.get("owner_class") if isinstance(spec, Mapping) else None
        if owner_class in meta_ids:
            errors.append(
                f"behaviors.{behavior_id}.owner_class must not be a meta ontology class in domain scope: {owner_class}"
            )
    axioms = data.get("axioms") if isinstance(data.get("axioms"), Mapping) else {}
    for axiom_id, spec in axioms.items():
        if not isinstance(spec, Mapping):
            continue
        for field in ("subject", "object"):
            if spec.get(field) in meta_ids:
                errors.append(
                    f"axioms.{axiom_id}.{field} must not be a meta ontology class in domain scope: {spec[field]}"
                )
    checks = []
    if data.get("behaviors"):
        checks.append(
            ("behaviors", lambda: validate_behaviors(domain, scope="domain", meta_classes=meta_ids))
        )
    if data.get("axioms"):
        checks.append(
            ("axioms", lambda: validate_axioms(domain, scope="domain", meta_classes=meta_ids))
        )
    for section, check in checks:
        try:
            check()
        except ValueError as exc:
            errors.append(f"{section}: {exc}")


def validate_extension(meta: Schema, domain: Schema | None) -> ValidationReport:
    """Return PASS/FAIL/NOT_RUN for a domain extension."""
    if domain is None:
        return ValidationReport(
            ValidationStatus.NOT_RUN,
            ("domain schema not found; run `schema init` to create it",),
        )

    data = _data(domain)
    errors: list[str] = []
    _mapping(data, "domain", errors)
    for key in sorted(set(data) - _DOMAIN_ALLOWED_KEYS):
        errors.append(f"domain: unexpected property {key}")
    for key in sorted(_DOMAIN_REQUIRED_KEYS - set(data)):
        errors.append(f"domain: missing required property {key}")

    if data.get("version") != "2.0.0":
        errors.append("domain.version must be 2.0.0")
    _string(data.get("ontology_id"), "domain.ontology_id", errors)
    namespace = _string(data.get("namespace"), "domain.namespace", errors)
    if namespace is not None and _namespace_overlap(meta, namespace):
        errors.append(f"domain.namespace overlaps the meta ontology namespace: {namespace}")

    extends = _mapping(data.get("extends", {}), "domain.extends", errors)
    expected = {
        "id": str(meta["ontology_id"]),
        "version": str(meta["version"]),
        "sha256": schema_source_hash(meta.path),
    }
    for key, expected_value in expected.items():
        actual = _string(extends.get(key), f"domain.extends.{key}", errors)
        if actual is not None and actual != expected_value:
            errors.append(
                f"domain.extends.{key} mismatch: expected {expected_value}, got {actual}"
            )

    meta_ids = set(registered_class_ids(meta))
    domain_ids = _validate_domain_classes(meta, data, errors)
    _validate_property_ids(data, errors)

    meta_properties = _mapping(meta["properties"], "meta.properties", errors)
    domain_properties = _mapping(data.get("properties", {}), "domain.properties", errors)
    meta_property_ids = {
        property_id
        for group in _PROPERTY_GROUPS
        for property_id in _mapping(meta_properties.get(group, {}), f"meta.properties.{group}", errors)
    }
    for group in _PROPERTY_GROUPS:
        left = _mapping(meta_properties.get(group, {}), f"meta.properties.{group}", errors)
        right = _mapping(domain_properties.get(group, {}), f"domain.properties.{group}", errors)
        for key in sorted(set(right) & meta_property_ids):
            errors.append(f"properties.{group}.{key} duplicates a meta ontology entry")

    meta_relation_properties = _mapping(
        meta_properties.get("relations", {}), "meta.properties.relations", errors
    )
    meta_relation_ids = set(meta.get("relations", {}))
    for relation_id, spec in meta_relation_properties.items():
        meta_relation_ids.add(str(relation_id))
        if isinstance(spec, Mapping):
            for key in ("verb", "reverse"):
                value = spec.get(key)
                if isinstance(value, str) and value:
                    meta_relation_ids.add(value)
    domain_relations = _mapping(data.get("relations", {}), "domain.relations", errors)
    for key in sorted(set(domain_relations) & meta_relation_ids):
        errors.append(f"relations.{key} duplicates a meta ontology entry")

    for section in ("relations", "behaviors", "axioms", "constraints"):
        left = _mapping(meta.get(section, {}), f"meta.{section}", errors)
        right = _mapping(data.get(section, {}), f"domain.{section}", errors)
        for key in sorted(set(left) & set(right)):
            errors.append(f"{section}.{key} duplicates a meta ontology entry")

    _validate_nested_terms(domain, meta_ids, errors)

    if errors:
        return ValidationReport(ValidationStatus.FAIL, tuple(sorted(set(errors))))
    return ValidationReport(ValidationStatus.PASS)


def compose_schemas(meta: Schema, domain: Schema | None) -> ComposedSchema:
    """Validate and merge one domain extension with its meta ontology."""
    report = validate_extension(meta, domain)
    if report.status != ValidationStatus.PASS or domain is None:
        raise CompositionError(report)

    meta_data = _data(meta)
    domain_data = _data(domain)
    errors: list[str] = []
    classes = _merge_mapping(
        _mapping(meta_data["classes"], "meta.classes", errors),
        _mapping(domain_data.get("classes", {}), "domain.classes", errors),
        "classes",
        errors,
    )
    properties = _merge_properties(
        _mapping(meta_data["properties"], "meta.properties", errors),
        _mapping(domain_data.get("properties", {}), "domain.properties", errors),
        errors,
    )
    relations = _merge_mapping(
        _mapping(meta_data.get("relations", {}), "meta.relations", errors),
        _mapping(domain_data.get("relations", {}), "domain.relations", errors),
        "relations",
        errors,
    )
    behaviors = _merge_mapping(
        _mapping(meta_data.get("behaviors", {}), "meta.behaviors", errors),
        _mapping(domain_data.get("behaviors", {}), "domain.behaviors", errors),
        "behaviors",
        errors,
    )
    axioms = _merge_mapping(
        _mapping(meta_data.get("axioms", {}), "meta.axioms", errors),
        _mapping(domain_data.get("axioms", {}), "domain.axioms", errors),
        "axioms",
        errors,
    )
    constraints = _merge_mapping(
        _mapping(meta_data.get("constraints", {}), "meta.constraints", errors),
        _mapping(domain_data.get("constraints", {}), "domain.constraints", errors),
        "constraints",
        errors,
    )
    if errors:
        raise CompositionError(ValidationReport(ValidationStatus.FAIL, tuple(sorted(set(errors)))))
    merged_data = copy.deepcopy(dict(meta_data))
    merged_data.update({
        "classes": classes,
        "properties": properties,
        "relations": relations,
        "behaviors": behaviors,
        "axioms": axioms,
        "constraints": constraints,
    })
    meta_source_hash = schema_source_hash(meta.path)
    domain_source_hash = _schema_bytes_hash(domain)
    combined_source_hash = _combined_hash(meta_source_hash, domain_source_hash, str(domain_data["namespace"]))
    return ComposedSchema(
        data=merged_data,
        path=meta.path,
        meta=meta,
        domain=domain,
        namespaces={
            "meta": copy.deepcopy(meta_data["namespace"]),
            "domain": str(domain_data["namespace"]),
        },
        classes=classes,
        properties=properties,
        relations=relations,
        behaviors=behaviors,
        axioms=axioms,
        constraints=constraints,
        meta_source_hash=meta_source_hash,
        domain_source_hash=domain_source_hash,
        source_hash=combined_source_hash,
    )


__all__ = ["ComposedSchema", "CompositionError", "compose_schemas", "validate_extension"]
