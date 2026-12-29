"""Standard entity batch export and consistency validation.

One batch is a set of ``entities``/``sources``/optional ``contents`` rows plus
model references and a coverage declaration. The same in-memory and
directory forms carry identical semantics; the batch format version is
independent of package and model versions.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from modules.knowledge.instance.document import view as document_view
from modules.knowledge.ontology.model.profile import parse_ontology_profile, require_writable_model

BATCH_FORMAT_VERSION = "1"
MANIFEST_NAME = "manifest.json"
MODELS_NAME = "models.json"
ENTITIES_NAME = "entities.jsonl"
SOURCES_NAME = "sources.jsonl"
CONTENTS_NAME = "contents.jsonl"


class BatchError(ValueError):
    """The batch is incomplete, inconsistent, or has an unsupported version."""


def _digest(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class EntityRecord:
    id: str
    local_id: str
    type: str
    title: str
    description: str
    hierarchy: str
    perspective: str
    layer_scope: str
    tags: tuple[str, ...]
    timestamp: str
    relations: tuple[dict[str, Any], ...] = ()
    extensions: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "local_id": self.local_id,
            "type": self.type,
            "title": self.title,
            "description": self.description,
            "hierarchy": self.hierarchy,
            "perspective": self.perspective,
            "layer_scope": self.layer_scope,
            "tags": list(self.tags),
            "timestamp": self.timestamp,
            "relations": [dict(item) for item in self.relations],
            "extensions": dict(self.extensions),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EntityRecord":
        if "model_version" in data:
            raise BatchError("批次实体的 model_version 必须保留在 extensions 中")
        return cls(
            id=str(data["id"]),
            local_id=str(data.get("local_id") or str(data["id"]).rsplit("/", 1)[-1]),
            type=str(data.get("type") or ""),
            title=str(data.get("title") or ""),
            description=str(data.get("description") or ""),
            hierarchy=str(data.get("hierarchy") or ""),
            perspective=str(data.get("perspective") or ""),
            layer_scope=str(data.get("layer_scope") or ""),
            tags=tuple(str(item) for item in data.get("tags") or ()),
            timestamp=str(data.get("timestamp") or ""),
            relations=tuple(dict(item) for item in data.get("relations") or ()),
            extensions=dict(data.get("extensions") or {}),
        )


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    path: str
    line_start: int
    line_end: int
    file_hash: str
    line_hash: str
    source_hash: str
    id: str | None = None
    title_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "path": self.path,
            "title_path": self.title_path,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "entity_id": self.id,
            "file_hash": self.file_hash,
            "line_hash": self.line_hash,
            "source_hash": self.source_hash,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SourceRecord":
        return cls(
            source_id=str(data["source_id"]),
            path=str(data["path"]),
            line_start=int(data["line_start"]),
            line_end=int(data["line_end"]),
            file_hash=str(data["file_hash"]),
            line_hash=str(data["line_hash"]),
            source_hash=str(data["source_hash"]),
            id=data.get("entity_id"),
            title_path=str(data.get("title_path") or ""),
        )


@dataclass(frozen=True)
class Batch:
    manifest: dict[str, Any]
    models: list[dict[str, Any]]
    entities: tuple[EntityRecord, ...]
    sources: tuple[SourceRecord, ...]
    contents: tuple[dict[str, Any], ...] = ()

    @property
    def batch_digest(self) -> str:
        # Manifest is hashed without its own digest/counts so read_batch can
        # recompute the same value from the loaded files.
        manifest = {k: v for k, v in self.manifest.items() if k not in ("batch_digest", "counts")}
        return _digest({
            "manifest": manifest,
            "models": self.models,
            "entities": [entity.to_dict() for entity in self.entities],
            "sources": [source.to_dict() for source in self.sources],
            "contents": list(self.contents),
        })

    def manifest_payload(self) -> dict[str, Any]:
        payload = dict(self.manifest)
        payload["batch_digest"] = self.batch_digest
        payload["counts"] = {
            "entities": len(self.entities),
            "sources": len(self.sources),
            "contents": len(self.contents),
        }
        return payload


def entity_from_text(text: str, *, source_path: str = "", layer_scope: str | None = None) -> EntityRecord:
    """Build an entity record from entity Markdown using the Profile contract."""
    document = document_view(text)
    metadata = document.metadata
    nested = metadata.get("ontology")
    strict = metadata if nested is None else metadata
    profile = parse_ontology_profile(strict, allow_legacy=True)
    relations: list[dict[str, Any]] = []
    for line in document.body.splitlines():
        stripped = line.strip()
        if stripped.startswith("- ") and ":" in stripped:
            verb, _sep, target = stripped[2:].partition(":")
            relations.append({"verb": verb.strip(), "target": target.strip()})
    extensions = {
        key: value for key, value in (nested if isinstance(nested, Mapping) else metadata).items()
        if key not in {
            "version", "id", "type", "title", "description", "tags", "timestamp", "hierarchy",
            "perspective", "layer_scope", "level", "ontology",
        }
    }
    return EntityRecord(
        id=profile.id,
        local_id=profile.local_id,
        type=profile.type,
        title=profile.title,
        description=profile.description,
        hierarchy=profile.hierarchy,
        perspective=profile.perspective or "",
        layer_scope=layer_scope or "",
        tags=tuple(profile.tags),
        timestamp=profile.timestamp,
        relations=tuple(relations),
        extensions=extensions,
    )


def build_batch(
    entities: Iterable[EntityRecord | Mapping[str, Any]],
    *,
    sources: Iterable[SourceRecord | Mapping[str, Any]] = (),
    contents: Iterable[Mapping[str, Any]] = (),
    models: Iterable[Mapping[str, Any]] = (),
    coverage: Mapping[str, Any] | None = None,
    extra_manifest: Mapping[str, Any] | None = None,
) -> Batch:
    normalized_entities = tuple(
        item if isinstance(item, EntityRecord) else EntityRecord.from_dict(item) for item in entities
    )
    normalized_sources = tuple(
        item if isinstance(item, SourceRecord) else SourceRecord.from_dict(item) for item in sources
    )
    manifest: dict[str, Any] = dict(extra_manifest or {})
    manifest.setdefault("format_version", BATCH_FORMAT_VERSION)
    manifest["coverage"] = dict(coverage or {})
    batch = Batch(
        manifest=manifest,
        models=[dict(item) for item in models],
        entities=normalized_entities,
        sources=normalized_sources,
        contents=tuple(dict(item) for item in contents),
    )
    return batch


def validate_batch(batch: Batch) -> list[str]:
    """Return problems; empty list means consistent."""
    problems: list[str] = []
    version = str(batch.manifest.get("format_version") or "")
    if version != BATCH_FORMAT_VERSION:
        problems.append(f"unsupported batch format_version: {version}")
    ids = {}
    for entity in batch.entities:
        if not entity.id:
            problems.append("entity id 不能为空")
            continue
        if entity.id in ids:
            problems.append(f"duplicate entity id: {entity.id}")
        ids[entity.id] = entity
        if not entity.local_id or "/" in entity.local_id:
            problems.append(f"entity local_id 非法: {entity.local_id}")
    for source in batch.sources:
        if not source.source_id or not source.path:
            problems.append("source 缺少 source_id 或 path")
        if source.line_end < source.line_start:
            problems.append(f"source 行范围非法: {source.source_id}")
    if not batch.manifest.get("coverage"):
        problems.append("manifest 缺少 coverage 声明")
    return problems


def write_batch(batch: Batch, directory: Path) -> list[Path]:
    """Write the standard batch directory. Manifest is written last."""
    problems = validate_batch(batch)
    if problems:
        raise BatchError("; ".join(problems))
    try:
        for model in batch.models:
            require_writable_model(model.get("version"), schema=True)
        for entity in batch.entities:
            if "model_version" in entity.extensions:
                require_writable_model(entity.extensions["model_version"])
    except ValueError as exc:
        raise BatchError(str(exc)) from exc
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def write_json(name: str, payload: Any) -> None:
        path = directory / name
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)

    def write_jsonl(name: str, rows: Iterable[Mapping[str, Any]]) -> None:
        path = directory / name
        lines = "".join(json.dumps(dict(row), ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
        path.write_text(lines, encoding="utf-8")
        written.append(path)

    write_json(MODELS_NAME, batch.models)
    write_jsonl(ENTITIES_NAME, (entity.to_dict() for entity in batch.entities))
    write_jsonl(SOURCES_NAME, (source.to_dict() for source in batch.sources))
    if batch.contents:
        write_jsonl(CONTENTS_NAME, batch.contents)
    write_json(MANIFEST_NAME, batch.manifest_payload())
    return written


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BatchError(f"{path.name}:{number} 非法 JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise BatchError(f"{path.name}:{number} 必须为对象")
        rows.append(value)
    return rows


def read_batch(directory: Path) -> Batch:
    """Read a standard batch directory and reject missing or mismatched manifest."""
    directory = Path(directory)
    manifest_path = directory / MANIFEST_NAME
    if not manifest_path.is_file():
        raise BatchError(f"缺少 {MANIFEST_NAME}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = str(manifest.get("format_version") or "")
    if version != BATCH_FORMAT_VERSION:
        raise BatchError(f"unsupported batch format_version: {version}")
    for name in (MODELS_NAME, ENTITIES_NAME, SOURCES_NAME):
        if not (directory / name).is_file():
            raise BatchError(f"缺少 {name}")
    models = json.loads((directory / MODELS_NAME).read_text(encoding="utf-8"))
    entities = tuple(EntityRecord.from_dict(row) for row in _read_jsonl(directory / ENTITIES_NAME))
    sources = tuple(SourceRecord.from_dict(row) for row in _read_jsonl(directory / SOURCES_NAME))
    contents = tuple(_read_jsonl(directory / CONTENTS_NAME)) if (directory / CONTENTS_NAME).is_file() else ()
    batch = Batch(manifest=manifest, models=models, entities=entities, sources=sources, contents=contents)
    problems = validate_batch(batch)
    if problems:
        raise BatchError("; ".join(problems))
    declared = manifest.get("batch_digest")
    if declared and declared != batch.batch_digest:
        raise BatchError("batch_digest 与内容不一致")
    return batch


__all__ = [
    "BATCH_FORMAT_VERSION",
    "Batch",
    "BatchError",
    "EntityRecord",
    "SourceRecord",
    "build_batch",
    "entity_from_text",
    "read_batch",
    "validate_batch",
    "write_batch",
]
