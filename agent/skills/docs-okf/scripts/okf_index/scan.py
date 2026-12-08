"""Scan a knowledge-base root into classified ``Document`` records.

Classification is purely syntactic and local to this task:

* ``knowledge/**`` with the nine required frontmatter fields -> ``entity``.
* a non-empty ``type`` without the nine fields -> ``doc-concept``.
* no ``type`` -> ``nonconcept``.
* syntactically invalid YAML frontmatter -> ``nonconcept`` plus a warning
  (surfaced by :func:`okf_index.db.build_index`), never a silent concept.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Tuple

import yaml

from okf_index.config import IndexConfig

NINE_FIELDS = (
    "type",
    "title",
    "description",
    "tags",
    "timestamp",
    "id",
    "perspective",
    "hierarchy",
    "layer_scope",
)

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
FRONTMATTER_START_RE = re.compile(r"\A---(?:\r?\n|\Z)")


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys."""


def _construct_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    mapping: dict = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError("重复 YAML 字段: %s" % key)
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


@dataclass
class Document:
    path: str
    layer: str
    kind: str
    type: Optional[str]
    title: Optional[str]
    description: Optional[str]
    tags: list[str]
    body: str
    raw: str
    content_hash: str
    mtime_ns: int
    is_concept: bool
    is_entity: bool
    timestamp: Optional[str] = None


def parse_frontmatter(raw: str) -> Tuple[dict, str, Optional[str]]:
    """Parse a YAML frontmatter block.

    Returns ``(meta, body, warning)``. ``body`` is ``raw`` with the frontmatter
    stripped; for an invalid block the original ``raw`` is kept and ``warning``
    is non-``None``.
    """
    match = FRONTMATTER_RE.match(raw)
    if not match:
        if FRONTMATTER_START_RE.match(raw):
            return {}, raw, "invalid YAML frontmatter: missing closing delimiter"
        return {}, raw, None
    block = match.group(1)
    body = raw[match.end():]
    try:
        data = yaml.load(block, Loader=_UniqueKeyLoader)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ValueError("frontmatter 顶层必须是映射")
        return data, body, None
    except Exception as exc:  # noqa: BLE001 - every parse failure is a warning
        return {}, raw, "invalid YAML frontmatter: %s" % exc


def _clean_string(value: Any) -> Optional[str]:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _clean_tags(value: Any) -> list:
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def _clean_timestamp(value: Any) -> Optional[str]:
    if isinstance(value, datetime):
        return value.isoformat()
    return _clean_string(value)


def scan_documents(config: IndexConfig) -> list[Document]:
    """Scan every ``*.md`` under ``config.doc_root`` into ``Document`` objects.

    Hidden path parts, symlinks and ``.knowledge-index`` are skipped.
    """
    documents: list[Document] = []
    doc_root = config.doc_root
    if not doc_root.is_dir():
        return documents

    for path in sorted(doc_root.rglob("*.md")):
        if path.is_symlink():
            continue
        rel = path.relative_to(doc_root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        try:
            raw_bytes = path.read_bytes()
        except OSError:
            continue
        raw = raw_bytes.decode("utf-8", errors="replace")
        meta, body, _warning = parse_frontmatter(raw)

        type_value = _clean_string(meta.get("type"))
        title = _clean_string(meta.get("title"))
        description = _clean_string(meta.get("description"))
        tags = _clean_tags(meta.get("tags"))
        timestamp = _clean_timestamp(meta.get("timestamp"))

        is_concept = type_value is not None
        is_entity = False
        if is_concept:
            has_nine = all(key in meta for key in NINE_FIELDS)
            under_knowledge = bool(rel.parts) and rel.parts[0] == "knowledge"
            is_entity = under_knowledge and has_nine

        if is_entity:
            kind = "entity"
        elif is_concept:
            kind = "doc-concept"
        else:
            kind = "nonconcept"

        documents.append(
            Document(
                path=rel.as_posix(),
                layer=config.layer,
                kind=kind,
                type=type_value,
                title=title,
                description=description,
                tags=tags,
                body=body,
                raw=raw,
                content_hash=hashlib.sha256(raw_bytes).hexdigest(),
                mtime_ns=path.stat().st_mtime_ns,
                is_concept=is_concept,
                is_entity=is_entity,
                timestamp=timestamp,
            )
        )

    return documents
