"""Whitelisted Markdown source scanning and section hashing."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Tuple

import yaml

from modules.knowledge.ontology.model.terms import Section

_REL_LINE = re.compile(r"^\s*-\s*([a-z_]+)\s*:\s*(.*)$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_EXCLUDED_NAMES = {"README.md", "AGENTS.md", "TODO-LIST.md"}
_DOC_FILES = ("DESIGN.md", "INDEX-GUIDE.md")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


@dataclass(frozen=True)
class ResolvedSourceConfig:
    repo_root: Path
    doc_root: Path
    knowledge_root: Path
    doc_dir: str


def _parse_docsconfig(path: Path) -> dict:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _value(config: Any, *names: str) -> Optional[Any]:
    if isinstance(config, Mapping):
        for name in names:
            if name in config:
                return config[name]
        return None
    for name in names:
        if hasattr(config, name):
            return getattr(config, name)
    return None


def resolve_source_config(config: Any) -> ResolvedSourceConfig:
    """Resolve a mapping, path, or .docsconfig source without shell evaluation."""
    if isinstance(config, (str, Path)):
        path = Path(config).expanduser().resolve()
        repo_root = path.parent if path.is_file() else path
        config_path = path if path.is_file() else path / ".docsconfig"
        if not config_path.is_file():
            raise ValueError(f"缺少 .docsconfig: {config_path}")
        values = _parse_docsconfig(config_path)
        doc_dir = values.get("DOC_DIR", "")
        if not doc_dir:
            raise ValueError(".docsconfig 缺少 DOC_DIR")
        doc_root = (repo_root / doc_dir).resolve()
        knowledge_root = (doc_root / "knowledge").resolve()
        return ResolvedSourceConfig(repo_root, doc_root, knowledge_root, doc_dir)

    repo_root_value = _value(config, "repo_root", "repo")
    doc_root_value = _value(config, "doc_root")
    knowledge_root_value = _value(config, "knowledge_root")
    if repo_root_value is None or doc_root_value is None:
        raise ValueError("source 配置缺少 repo_root/doc_root")
    repo_root = Path(repo_root_value).expanduser().resolve()
    doc_root = Path(doc_root_value).expanduser().resolve()
    if knowledge_root_value is None:
        knowledge_root_value = doc_root / "knowledge"
    knowledge_root = Path(knowledge_root_value).expanduser().resolve()
    try:
        doc_dir = doc_root.relative_to(repo_root).as_posix()
    except ValueError as exc:
        raise ValueError("doc_root 必须位于 repo_root 内") from exc
    if not (doc_root == knowledge_root or doc_root in knowledge_root.parents):
        raise ValueError("knowledge_root 必须位于 doc_root 内")
    return ResolvedSourceConfig(repo_root, doc_root, knowledge_root, doc_dir)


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


def relation_records(body: str, line_start: int = 1) -> list[tuple[str, str, int]]:
    """Read (verb, target, line) from inline and nested Markdown relation lists."""
    records: list[tuple[str, str, int]] = []
    in_body = False
    current_verb: Optional[str] = None
    for offset, raw in enumerate(body.splitlines()):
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
                    records.append((current_verb, target, line_start + offset))
            continue
        if current_verb and stripped.startswith("- "):
            for target in _extract_targets(stripped[2:]):
                records.append((current_verb, target, line_start + offset))
    return records


def _split_frontmatter(raw: str) -> Tuple[dict, str, int]:
    lines = raw.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, raw, 1
    closing = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            closing = index
            break
    if closing is None:
        return {}, raw, 1
    try:
        metadata = yaml.safe_load("".join(lines[1:closing])) or {}
    except yaml.YAMLError:
        metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    body = "".join(lines[closing + 1 :])
    return metadata, body, closing + 2


def _metadata_identity(metadata: Mapping[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    ontology = metadata.get("ontology")
    if isinstance(ontology, Mapping):
        id = ontology.get("id")
        title = ontology.get("title")
        return (
            id if isinstance(id, str) and id else None,
            title if isinstance(title, str) and title else None,
        )
    id = metadata.get("id")
    title = metadata.get("title")
    return (
        id if isinstance(id, str) and id else None,
        title if isinstance(title, str) and title else None,
    )


def _relative_path(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root).as_posix()
    except ValueError as exc:
        raise ValueError(f"source 路径越出仓库: {path}") from exc


def _hash_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _make_section(
    *,
    path: str,
    title_path: str,
    lines: Sequence[str],
    start: int,
    end: int,
    body: str,
    id: Optional[str],
    file_hash: str,
) -> Section:
    line_text = "".join(lines[start - 1 : end])
    line_hash = _hash_bytes(line_text.encode("utf-8"))
    payload = {
        "path": path,
        "title_path": title_path,
        "line_start": start,
        "line_end": end,
        "line_hash": line_hash,
        "file_hash": file_hash,
        "id": id,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    source_hash = _hash_bytes(encoded)
    return Section(
        path=path,
        title_path=title_path,
        line_start=start,
        line_end=end,
        body=body,
        file_hash=file_hash,
        line_hash=line_hash,
        source_hash=source_hash,
        source_id="src-" + source_hash[:32],
        id=id,
    )


def scan_file(path: Path, config: Any) -> list:
    resolved = config if isinstance(config, ResolvedSourceConfig) else resolve_source_config(config)
    path = Path(path).resolve()
    if not path.is_file() or path.is_symlink():
        return []
    relative = _relative_path(path, resolved.repo_root)
    raw_bytes = path.read_bytes()
    raw = raw_bytes.decode("utf-8")
    metadata, body, body_start = _split_frontmatter(raw)
    id, document_title = _metadata_identity(metadata)
    all_lines = raw.splitlines(keepends=True)
    body_lines = body.splitlines(keepends=True)
    file_hash = _hash_bytes(raw_bytes)
    root_title = document_title or path.stem
    headings: list = []
    fence = None
    section_start = body_start
    sections = []

    def finish(end: int) -> None:
        if end < section_start:
            return
        text = "".join(all_lines[section_start - 1 : end])
        if not text.strip():
            return
        title_path = " > ".join(item[1] for item in headings) or root_title
        sections.append(
            _make_section(
                path=relative,
                title_path=title_path,
                lines=all_lines,
                start=section_start,
                end=end,
                body=text,
                id=id,
                file_hash=file_hash,
            )
        )

    for offset, line in enumerate(body_lines):
        line_number = body_start + offset
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
            continue
        if fence is not None:
            continue
        match = _HEADING_RE.match(line.rstrip("\r\n"))
        if not match:
            continue

        finish(line_number - 1)
        level = len(match.group(1))
        title = match.group(2).strip()
        while headings and headings[-1][0] >= level:
            headings.pop()
        headings.append((level, title))
        section_start = line_number

    finish(body_start + len(body_lines) - 1)
    return sections


def _excluded(relative: Path) -> bool:
    if any(part.startswith(".") for part in relative.parts):
        return True
    return relative.name in _EXCLUDED_NAMES


def whitelisted_files(config: Any) -> list:
    resolved = resolve_source_config(config)
    paths = []
    for path in sorted(resolved.knowledge_root.rglob("*.md")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            relative = path.relative_to(resolved.doc_root)
        except ValueError:
            continue
        if _excluded(relative):
            continue
        paths.append(path)
    for name in _DOC_FILES:
        path = resolved.doc_root / name
        if path.is_file() and not path.is_symlink():
            paths.append(path)
    return sorted(set(paths), key=lambda item: item.as_posix())


def scan_sections(config: Any) -> list:
    """Scan the exact FTS whitelist into deterministic section records."""
    resolved = resolve_source_config(config)
    sections = []
    for path in whitelisted_files(resolved):
        sections.extend(scan_file(path, resolved))
    return sorted(sections, key=lambda item: (item.path, item.line_start, item.line_end, item.source_id))


def default_db_path(config: Any) -> Path:
    resolved = resolve_source_config(config)
    return resolved.doc_root / ".knowledge-index" / "knowledge.sqlite3"
