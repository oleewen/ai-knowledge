"""Strict term, quad, graph, and source models for the ontology store."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Optional, Tuple


class TermKind(str, Enum):
    IRI = "iri"
    LITERAL = "literal"
    BLANK = "blank"


class GraphIRI(str, Enum):
    META = "urn:ai-knowledge:graph:meta"
    DOMAIN = "urn:ai-knowledge:graph:domain"
    ASSERTED = "urn:ai-knowledge:graph:asserted"
    INFERRED = "urn:ai-knowledge:graph:inferred"
    FEDERATION = "urn:ai-knowledge:graph:federation"
    ONTOLOGY = "urn:ai-knowledge:graph:ontology"


GRAPH_ROWS = (
    ("meta", GraphIRI.META.value),
    ("domain", GraphIRI.DOMAIN.value),
    ("asserted", GraphIRI.ASSERTED.value),
    ("inferred", GraphIRI.INFERRED.value),
    ("federation", GraphIRI.FEDERATION.value),
)

REQUIRED_TABLES = (
    "terms",
    "quads",
    "graphs",
    "sources",
    "builds",
    "document_sections",
    "document_sections_fts",
    "schema_terms",
    "schema_terms_fts",
    "meta",
    "quad_sources",
    "inference_rules",
    "inference_premises",
)

QUAD_INDEXES = {
    "idx_quads_spog": ("subject_id", "predicate_id", "object_id", "graph_id"),
    "idx_quads_posg": ("predicate_id", "object_id", "subject_id", "graph_id"),
    "idx_quads_gspo": ("graph_id", "subject_id", "predicate_id", "object_id"),
    "idx_quads_source_id": ("source_id",),
    "idx_quads_graph_id": ("graph_id",),
}

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _hash(value: str, label: str) -> str:
    if not isinstance(value, str) or not _HASH_RE.fullmatch(value):
        raise ValueError(f"{label} 必须是 64 位小写 sha256")
    return value


@dataclass(frozen=True)
class Term:
    """An RDF term with SQLite-friendly normalization."""

    kind: TermKind
    value: str
    datatype: Optional[str] = None
    language: Optional[str] = None

    def __post_init__(self) -> None:
        try:
            kind = self.kind if isinstance(self.kind, TermKind) else TermKind(self.kind)
        except ValueError as exc:
            raise ValueError(f"非法 term kind: {self.kind}") from exc
        if not isinstance(self.value, str) or not self.value:
            raise ValueError("term value 必须为非空字符串")
        if self.datatype is not None and not isinstance(self.datatype, str):
            raise ValueError("term datatype 必须为字符串")
        if self.language is not None and not isinstance(self.language, str):
            raise ValueError("term language 必须为字符串")
        datatype = self.datatype or ""
        language = self.language.lower() if self.language else ""
        if not isinstance(datatype, str) or not isinstance(language, str):
            raise ValueError("term datatype/language 必须为字符串")
        if kind is not TermKind.LITERAL and (datatype or language):
            raise ValueError("iri/blank term 不得携带 datatype 或 language")
        if datatype and language:
            raise ValueError("literal term 不得同时携带 datatype 与 language")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "datatype", datatype or None)
        object.__setattr__(self, "language", language or None)


@dataclass(frozen=True)
class Source:
    """A source section with file, line, and normalized source hashes."""

    source_id: str
    path: str
    title_path: str
    line_start: int
    line_end: int
    file_hash: str
    line_hash: str
    source_hash: str
    full_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, str) or not self.source_id:
            raise ValueError("source_id 必须为非空字符串")
        if not isinstance(self.path, str) or not self.path:
            raise ValueError("source path 必须为非空字符串")
        if not isinstance(self.title_path, str) or not self.title_path:
            raise ValueError("source title_path 必须为非空字符串")
        if self.line_start < 1 or self.line_end < self.line_start:
            raise ValueError("source 行范围非法")
        _hash(self.file_hash, "file_hash")
        _hash(self.line_hash, "line_hash")
        _hash(self.source_hash, "source_hash")
        if self.full_id is not None and not isinstance(self.full_id, str):
            raise ValueError("full_id 必须为字符串或 None")


@dataclass(frozen=True)
class Section:
    """A frontmatter-excluded Markdown section."""

    path: str
    title_path: str
    line_start: int
    line_end: int
    body: str
    file_hash: str
    line_hash: str
    source_hash: str
    source_id: str
    full_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.body, str):
            raise ValueError("section body 必须为字符串")
        Source(
            self.source_id,
            self.path,
            self.title_path,
            self.line_start,
            self.line_end,
            self.file_hash,
            self.line_hash,
            self.source_hash,
            self.full_id,
        )

    def as_source(self) -> Source:
        return Source(
            source_id=self.source_id,
            path=self.path,
            title_path=self.title_path,
            line_start=self.line_start,
            line_end=self.line_end,
            file_hash=self.file_hash,
            line_hash=self.line_hash,
            source_hash=self.source_hash,
            full_id=self.full_id,
        )


@dataclass(frozen=True)
class Quad:
    """One quad with a primary source and deterministic source union."""

    graph: GraphIRI
    subject: Term
    predicate: Term
    object: Term
    sources: Tuple[Source, ...]
    origin: str = "asserted"

    def __post_init__(self) -> None:
        try:
            graph = self.graph if isinstance(self.graph, GraphIRI) else GraphIRI(self.graph)
        except ValueError as exc:
            raise ValueError(f"非法 graph IRI: {self.graph}") from exc
        if not isinstance(self.subject, Term) or not isinstance(self.predicate, Term) or not isinstance(self.object, Term):
            raise ValueError("quad 的 subject/predicate/object 必须为 Term")
        if self.subject.kind is TermKind.LITERAL:
            raise ValueError("RDF subject 不得为 literal")
        if self.predicate.kind is not TermKind.IRI:
            raise ValueError("RDF predicate 必须为 IRI")
        if self.origin not in {"asserted", "inferred", "federation"}:
            raise ValueError(f"非法 quad origin: {self.origin}")
        sources = unique_sources(self.sources)
        if not sources:
            raise ValueError("quad 至少需要一个 source")
        object.__setattr__(self, "graph", graph)
        object.__setattr__(self, "sources", sources)

    @property
    def primary_source(self) -> Source:
        return self.sources[0]

    @property
    def source_id(self) -> str:
        return self.primary_source.source_id


def unique_sources(values: Iterable[Source]) -> Tuple[Source, ...]:
    by_id = {}
    for item in values:
        existing = by_id.get(item.source_id)
        if existing is not None and existing != item:
            raise ValueError(f"source_id 冲突: {item.source_id}")
        by_id[item.source_id] = item
    return tuple(by_id[key] for key in sorted(by_id))
