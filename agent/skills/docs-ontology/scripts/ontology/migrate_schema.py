"""Pure 1.x -> 2.0.0 ontology schema migration."""
from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

SCHEMA_VERSION = "2.0.0"
GRAPHS = {
    "meta": "urn:ai-knowledge:graph:meta",
    "domain": "urn:ai-knowledge:graph:domain",
    "asserted": "urn:ai-knowledge:graph:asserted",
    "inferred": "urn:ai-knowledge:graph:inferred",
    "federation": "urn:ai-knowledge:graph:federation",
}


def migrate_schema(data: Mapping[str, Any]) -> dict[str, Any]:
    """Return a deterministic, idempotent v2 schema mapping."""
    out = copy.deepcopy(dict(data))
    properties = out.get("properties") if isinstance(out.get("properties"), Mapping) else {}
    profiles = out.get("profiles") if isinstance(out.get("profiles"), Mapping) else {}
    entity = profiles.get("entity") if isinstance(profiles.get("entity"), Mapping) else {}
    metadata_fields = entity.get("metadata_fields") if isinstance(entity.get("metadata_fields"), Mapping) else {}
    verbs = properties.get("verbs") if isinstance(properties.get("verbs"), Mapping) else {}
    meta_properties = properties.get("meta") if isinstance(properties.get("meta"), Mapping) else metadata_fields
    relation_properties = properties.get("relations") if isinstance(properties.get("relations"), Mapping) else verbs
    data_properties = properties.get("data") if isinstance(properties.get("data"), Mapping) else {}

    out["schema_version"] = SCHEMA_VERSION
    out.setdefault("ontology_id", "ai-knowledge/meta-ontology")
    out.setdefault("extends", None)
    out["graphs"] = dict(GRAPHS)
    out["properties"] = {
        "meta": copy.deepcopy(dict(meta_properties)),
        "data": copy.deepcopy(dict(data_properties)),
        "relations": copy.deepcopy(dict(relation_properties)),
    }
    entity = copy.deepcopy(dict(entity))
    entity.pop("metadata_fields", None)
    entity["fields"] = {
        "meta": sorted(meta_properties),
        "relations": sorted(relation_properties),
    }
    profiles = copy.deepcopy(dict(profiles))
    profiles["entity"] = entity
    out["profiles"] = profiles
    out.setdefault("behaviors", {})
    out.setdefault("axioms", {})
    out.setdefault("constraints", {})
    return out


__all__ = ["migrate_schema"]
