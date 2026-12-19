"""Strict term/quad SQLite storage and atomic asserted-store builds."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from modules.knowledge.ontology.storage.sqlite_store import StrictStore

from modules.knowledge.ontology.storage.atomic import atomic_replace_db
from modules.knowledge.ontology.storage.fts import FTSUnavailable, build_fts, build_schema_terms, fts5_trigram_available
from modules.knowledge.ontology.model.terms import GRAPH_ROWS, QUAD_INDEXES, GraphIRI, Quad, Section, Source, Term, unique_sources
_ONTOLOGY_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_SCHEMA_PATH = _ONTOLOGY_ROOT / "model" / "schemas" / "schema.json"
from modules.knowledge.ontology.model.source import default_db_path, scan_sections
from modules.knowledge.ontology.model.status import ValidationStatus

@dataclass(frozen=True)
class StoreBuildResult:
    status: ValidationStatus
    db_path: Path
    build_id: Optional[str]
    schema_hash: Optional[str]
    source_hash: Optional[str]
    source_count: int
    quad_count: int
    section_count: int
    messages: tuple = ()


def _key_description(triple: Any) -> str:
    try:
        return " ".join(item.n3() for item in triple)
    except Exception:
        return repr(triple)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _schema_data(schema: Any) -> Mapping[str, Any]:
    if hasattr(schema, "data") and isinstance(schema.data, Mapping):
        return schema.data
    if isinstance(schema, Mapping):
        return schema
    return {}


def _schema_hash(schema: Any) -> str:
    data = _schema_data(schema)
    algorithm = str(data.get("build", {}).get("source_hash_algorithm", "sha256"))
    path = getattr(schema, "path", None)
    if path is not None and Path(path).is_file():
        return hashlib.new(algorithm, Path(path).read_bytes()).hexdigest()
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.new(algorithm, payload).hexdigest()


def _default_schema_data() -> Mapping[str, Any]:
    try:
        data = json.loads(_DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read default schema {_DEFAULT_SCHEMA_PATH}: {exc}") from exc
    if not isinstance(data, Mapping):
        raise ValueError(f"default schema root must be an object: {_DEFAULT_SCHEMA_PATH}")
    return data


def _schema_build_id(schema: Mapping[str, Any], source_hash: str) -> str:
    policy = schema["build"]["build_id"]
    values = {
        "generator_version": schema["build"]["generator_version"],
        "source_hash": source_hash,
    }
    payload = "\0".join(str(values[name]) for name in policy["inputs"]).encode("utf-8")
    digest = hashlib.new(policy["algorithm"], payload).hexdigest()[: int(policy["digest_length"])]
    return f"{policy['prefix']}{digest}"


def _source_hash(sources: Iterable[Source]) -> str:
    values = sorted({source.source_hash for source in sources})
    return hashlib.sha256("\0".join(values).encode("utf-8")).hexdigest()


def _normalized_quad_count(quads: Iterable[Quad]) -> int:
    return len(
        {
            (quad.graph.value, quad.subject, quad.predicate, quad.object, quad.origin)
            for quad in quads
        }
    )


def _scan_config_sections(config: Any) -> list:
    if isinstance(config, Mapping) and config.get("bundle") and not config.get("doc_root") and not config.get("doc_roots"):
        config = {
            "repo_root": Path(config.get("repo_root") or config.get("repo") or Path.cwd()),
            "doc_root": Path(config["bundle"]),
            "knowledge_root": Path(config["bundle"]) / "knowledge",
        }
    if isinstance(config, Mapping) and config.get("doc_roots"):
        repo = Path(config.get("repo_root", Path.cwd())).resolve()
        sections = []
        for doc_root in config["doc_roots"]:
            doc = Path(doc_root)
            if not doc.is_absolute():
                doc = repo / doc
            sections.extend(scan_sections({
                "repo_root": repo,
                "doc_root": doc,
                "knowledge_root": doc / "knowledge",
            }))
        return sorted(sections, key=lambda item: (item.path, item.line_start, item.line_end, item.source_id))
    return scan_sections(config)


def build_asserted_store(config: Any, schema: Any, sources: Iterable, db_path: Path, *, inferences: Iterable = (), build_id: Optional[str] = None) -> StoreBuildResult:
    """Build sections/sources/quads into a same-directory temporary database."""
    target = Path(db_path) if db_path is not None else default_db_path(config)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = _schema_data(schema)
    schema_hash = _schema_hash(schema)
    generator_version = str(data.get("build", {}).get("generator_version", "unknown"))
    source_items = list(sources)
    sections = _scan_config_sections(config)
    source_records = [section.as_source() for section in sections]
    quads = []
    for item in source_items:
        if isinstance(item, Source):
            source_records.append(item)
        elif isinstance(item, Section):
            source_records.append(item.as_source())
        elif isinstance(item, Quad):
            quads.append(item)
            source_records.extend(item.sources)
        else:
            raise TypeError(f"不支持的 source 输入: {type(item).__name__}")
    ordered_sources = unique_sources(source_records)
    aggregate_hash = _source_hash(ordered_sources)
    policy_data = data
    if not isinstance(policy_data.get("build"), Mapping) or "build_id" not in policy_data["build"]:
        policy_data = _default_schema_data()
    generated_build_id = _schema_build_id(policy_data, aggregate_hash)
    build_id = build_id or generated_build_id

    probe = sqlite3.connect(":memory:")
    try:
        available = fts5_trigram_available(probe)
    finally:
        probe.close()
    if not available:
        return StoreBuildResult(
            ValidationStatus.NOT_RUN,
            target,
            build_id,
            schema_hash,
            aggregate_hash,
            len(ordered_sources),
            _normalized_quad_count(quads),
            len(sections),
            ("FTS5 trigram tokenizer unavailable",),
        )

    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.tmp-",
        suffix=".sqlite3",
        dir=str(target.parent),
    )
    os.close(descriptor)
    temp_path = Path(temp_name)
    temp_path.unlink()
    started_at = _utc_now()
    store = None
    try:
        store = StrictStore(temp_path)
        store.initialize()
        for source in ordered_sources:
            store.add_source(source)
        for section in sections:
            store.add_section(section)
        quad_ids = {}
        for quad in quads:
            quad_id = store.add_quad(quad)
            quad_ids[(quad.graph.value, quad.subject, quad.predicate, quad.object, quad.origin)] = quad_id
        for record in inferences:
            target_quad = getattr(record, "target_quad", None)
            premise_quads = getattr(record, "premise_quads", ()) or ()
            if target_quad is None:
                raise ValueError("推理记录缺少 target_quad")
            target_key = (
                target_quad.graph.value,
                target_quad.subject,
                target_quad.predicate,
                target_quad.object,
                target_quad.origin,
            )
            if target_key not in quad_ids:
                raise ValueError("推理目标 quad 未持久化")
            premise_ids = []
            for premise_quad in premise_quads:
                premise_key = (
                    premise_quad.graph.value,
                    premise_quad.subject,
                    premise_quad.predicate,
                    premise_quad.object,
                    premise_quad.origin,
                )
                if premise_key not in quad_ids:
                    raise ValueError("推理前提 quad 未持久化")
                premise_ids.append(quad_ids[premise_key])
            if not premise_ids:
                raise ValueError("推理记录缺少 premise_quads")
            store.add_inference_record(
                rule_id=record.rule_id,
                build_id=build_id,
                inferred_quad_id=quad_ids[target_key],
                premise_quad_ids=premise_ids,
                description=_key_description(record.triple),
            )
        persisted_quad_count = int(
            store.connection.execute("SELECT COUNT(*) FROM quads").fetchone()[0]
        )
        build_fts(store.connection, sections)
        meta_view = getattr(schema, "meta", None)
        domain_view = getattr(schema, "domain", None)
        if meta_view is not None and hasattr(meta_view, "data") and domain_view is not None and hasattr(domain_view, "data"):
            schema_layers = (("meta", meta_view.data), ("domain", domain_view.data))
        else:
            schema_layers = (("meta", data),)
        build_schema_terms(store.connection, schema_layers)
        completed_at = _utc_now()
        store.add_build(
            build_id=build_id,
            schema_hash=schema_hash,
            generator_version=generator_version,
            source_hash=aggregate_hash,
            parser_version="1",
            started_at=started_at,
            completed_at=completed_at,
            status=ValidationStatus.PASS.value,
        )
        for key, value in {
            "schema_hash": schema_hash,
            "version": str(data.get("version", "unknown")),
            "generator_version": generator_version,
            "build_id": build_id,
            "source_hash": aggregate_hash,
            "build_status": ValidationStatus.PASS.value,
            "fts_tokenizer": "trigram",
            "fts_status": ValidationStatus.PASS.value,
        }.items():
            store.set_meta(key, value)
        store.close()
        store = None
        atomic_replace_db(temp_path, target)
        return StoreBuildResult(
            ValidationStatus.PASS,
            target,
            build_id,
            schema_hash,
            aggregate_hash,
            len(ordered_sources),
            persisted_quad_count,
            len(sections),
        )
    except FTSUnavailable as exc:
        if store is not None:
            store.close()
        if temp_path.exists():
            temp_path.unlink()
        return StoreBuildResult(
            ValidationStatus.NOT_RUN,
            target,
            build_id,
            schema_hash,
            aggregate_hash,
            len(ordered_sources),
            _normalized_quad_count(quads),
            len(sections),
            (str(exc),),
        )
    except Exception:
        if store is not None:
            store.close()
        if temp_path.exists():
            temp_path.unlink()
        raise
