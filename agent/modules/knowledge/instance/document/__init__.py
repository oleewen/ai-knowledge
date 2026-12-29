"""Document expression, field/body preview, lossless reads and atomic writes.

Logic entities are separated from their document expression and original
snapshot. Local edits preview field/body differences without touching the
file; a write requires an unchanged baseline and goes through the Foundation
filesystem atomic replace interface.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from modules.core.foundation.common import filesystem
from modules.core.foundation.common.markdown import parse_markdown
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import check_runtime_metadata, require_writable_model
from modules.knowledge.instance.document import markdown
from modules.knowledge.instance.document.identity_paths import (
    EntityIdentity,
    _host_conflict,
    _perspective_and_layer,
    entity_iri,
    expected_relpath,
    node_key,
    resolve_entity_identity,
)

_ONTOLOGY_ROOT = Path(__file__).resolve().parents[2] / "ontology"


class DocumentError(RuntimeError):
    """Preview or write was rejected."""


class BaselineConflict(DocumentError):
    """The file changed since the snapshot was taken."""


@dataclass(frozen=True)
class FieldChange:
    field: str
    before: Any
    after: Any

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "before": self.before, "after": self.after}


@dataclass(frozen=True)
class BodyChange:
    start: int
    end: int
    before: str
    after: str

    def to_dict(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "before": self.before, "after": self.after}


@dataclass(frozen=True)
class Preview:
    path: Path
    fields: tuple[FieldChange, ...]
    body: tuple[BodyChange, ...]
    original: bytes
    updated: bytes

    @property
    def changed(self) -> bool:
        return self.original != self.updated

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "changed": self.changed,
            "original_digest": hashlib.sha256(self.original).hexdigest(),
            "updated_digest": hashlib.sha256(self.updated).hexdigest(),
            "fields": [item.to_dict() for item in self.fields],
            "body": [item.to_dict() for item in self.body],
        }


def parse_document(text: str) -> tuple[dict[str, Any], str, int]:
    """Return (frontmatter, body, body_start_offset) without normalizing bytes."""
    match = frontmatter.FRONTMATTER_RE.match(text)
    if not match:
        return {}, text, 0
    try:
        metadata = frontmatter.parse(match.group(1))
    except ValueError as exc:
        raise DocumentError(f"frontmatter 解析失败: {exc}") from exc
    return metadata, text[match.end():], match.end()


def _flatten(metadata: Mapping[str, Any]) -> dict[str, Any]:
    nested = metadata.get("ontology")
    if isinstance(nested, Mapping):
        output = dict(nested)
        for key in ("version", "id", "type", "title", "description", "tags", "timestamp", "hierarchy"):
            if key in nested:
                output.setdefault(key, nested[key])
        return output
    return dict(metadata)


@dataclass(frozen=True)
class DocumentView:
    metadata: dict[str, Any]
    body: str
    body_start: int
    fields: dict[str, Any]


def view(text: str) -> DocumentView:
    metadata, body, start = parse_document(text)
    return DocumentView(metadata, body, start, _flatten(metadata))


_INSPECT_REQUIRED = ("id", "type", "title", "description", "hierarchy")


def inspect(text: str) -> dict[str, Any]:
    """Read-only identity and structure check. Never writes the document."""
    issues: list[str] = []
    try:
        parsed = view(text)
    except DocumentError as exc:
        return {
            "ok": False,
            "missing": list(_INSPECT_REQUIRED),
            "issues": [str(exc)],
            "fields": {},
            "writes": False,
        }
    fields = parsed.fields
    missing = [name for name in _INSPECT_REQUIRED if not str(fields.get(name) or "").strip()]
    if missing:
        issues.append("缺少必填字段: " + ", ".join(missing))
    if not parsed.body.strip():
        issues.append("正文为空")
    return {
        "ok": not missing and not issues,
        "missing": missing,
        "issues": issues,
        "fields": dict(fields),
        "writes": False,
    }


def _render_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(json.dumps(item, ensure_ascii=False) for item in value) + "]"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def preview_fields(text: str, changes: Mapping[str, Any]) -> Preview:
    """Preview metadata field updates; nested ``ontology`` values stay nested."""
    document_view = view(text)
    metadata = json.loads(json.dumps(document_view.metadata, ensure_ascii=False, default=str))
    nested = isinstance(metadata.get("ontology"), Mapping)
    target = metadata["ontology"] if nested else metadata
    field_changes: list[FieldChange] = []
    for key, value in changes.items():
        if key not in target:
            raise DocumentError(f"未知字段: {key}")
        if key in ("id", "hierarchy", "type", "perspective", "layer_scope") and not isinstance(value, (str, list)):
            raise DocumentError(f"字段类型非法: {key}")
        if target[key] != value:
            field_changes.append(FieldChange(key, target[key], value))
            target[key] = value
    if not field_changes:
        return Preview(Path(), (), (), text.encode("utf-8"), text.encode("utf-8"))

    lines = ["---"]
    if nested:
        lines.append("ontology:")
        for key, value in target.items():
            lines.append(f"  {key}: {_render_scalar(value)}")
    else:
        for key, value in target.items():
            lines.append(f"{key}: {_render_scalar(value)}")
    lines.append("---")
    rendered = "\n".join(lines) + "\n"
    updated = rendered + document_view.body
    return Preview(Path(), tuple(field_changes), (), text.encode("utf-8"), updated.encode("utf-8"))


def preview_body(text: str, start: int, end: int, replacement: str) -> Preview:
    """Preview a local byte-range replacement inside the original text."""
    raw = text.encode("utf-8")
    start = max(0, int(start))
    end = min(len(raw), int(end))
    if end < start:
        raise DocumentError("正文范围非法")
    after = replacement.encode("utf-8")
    updated = raw[:start] + after + raw[end:]
    change = BodyChange(start, end, raw[start:end].decode("utf-8", errors="replace"), replacement)
    return Preview(Path(), (), (change,), raw, updated)


def preview_section(text: str, heading: str, replacement: str) -> Preview:
    """Replace one ``## heading`` section body while preserving surrounding bytes."""
    raw = text.encode("utf-8")
    parsed = _parse_section_bounds(raw, heading)
    if parsed is None:
        raise DocumentError(f"未找到章节: {heading}")
    start, end = parsed
    updated = raw[:start] + replacement.encode("utf-8") + raw[end:]
    change = BodyChange(start, end, raw[start:end].decode("utf-8", errors="replace"), replacement)
    return Preview(Path(), (), (change,), raw, updated)


def _parse_section_bounds(raw: bytes, heading: str) -> tuple[int, int] | None:
    """Locate the body range of one ``## heading`` section (exclusive of next H2)."""
    marker = f"## {heading}".encode("utf-8")
    start = raw.find(marker)
    if start < 0:
        return None
    line_start = raw.rfind(b"\n", 0, start)
    line_start = 0 if line_start < 0 else line_start + 1
    body_start = raw.find(b"\n", start)
    body_start = len(raw) if body_start < 0 else body_start + 1
    nxt = raw.find(b"\n## ", body_start)
    end = len(raw) if nxt < 0 else nxt + 1
    return body_start, end


def check_write(content: bytes) -> None:
    if not content.startswith(b"---"):
        return
    parsed = view(content.decode("utf-8"))
    try:
        check_runtime_metadata(parsed.metadata)
        check_runtime_metadata(parsed.fields)
        if "model_version" in parsed.fields:
            require_writable_model(parsed.fields["model_version"])
    except ValueError as exc:
        raise DocumentError(str(exc)) from exc


def apply_preview(root: Path, relative: str, preview: Preview, expected: filesystem.Snapshot | None = None) -> filesystem.Snapshot:
    """Write a previewed change atomically against an unchanged baseline."""
    if not preview.changed:
        raise DocumentError("预览没有变更")
    try:
        snapshot, current = filesystem.read_snapshot(root, relative)
    except FileNotFoundError as exc:
        raise DocumentError(f"文件不存在: {relative}") from exc
    if expected is not None and snapshot != expected:
        raise BaselineConflict(f"基线冲突: {relative}")
    if current != preview.original:
        raise BaselineConflict(f"文件已变化: {relative}")
    check_write(current)
    check_write(preview.updated)
    try:
        return filesystem.replace(root, relative, snapshot, preview.updated)
    except filesystem.Conflict as exc:
        raise BaselineConflict(f"基线冲突: {relative}") from exc


def snapshot(root: Path, relative: str) -> tuple[filesystem.Snapshot, bytes]:
    return filesystem.read_snapshot(root, relative)


def create(root: Path, relative: str, content: bytes) -> filesystem.Snapshot:
    """Create a new document exclusively, then return its snapshot."""
    if not isinstance(content, bytes):
        raise TypeError("expected bytes")
    check_write(content)
    root = Path(root)
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(target, flags, 0o644)
    except FileExistsError as exc:
        raise DocumentError(f"文件已存在: {relative}") from exc
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        if target.exists():
            target.unlink()
        raise
    state, current = snapshot(root, relative)
    if current != content:
        raise DocumentError(f"新建后内容失配: {relative}")
    return state


def document_digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


__all__ = [
    "BaselineConflict",
    "BodyChange",
    "DocumentError",
    "DocumentView",
    "EntityIdentity",
    "FieldChange",
    "Preview",
    "apply_preview",
    "check_write",
    "create",
    "document_digest",
    "entity_iri",
    "expected_relpath",
    "inspect",
    "markdown",
    "node_key",
    "parse_document",
    "parse_markdown",
    "preview_body",
    "preview_fields",
    "preview_section",
    "resolve_entity_identity",
    "snapshot",
    "view",
]
