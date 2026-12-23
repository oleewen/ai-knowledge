"""knowledge-links.yaml strict codec: scalars, JSONL-like entries, renderer.

Rules come from the federation contract: single-line strings, no multiline
YAML, no anchors/objects/inline comments; writes always emit double quotes;
``entity_ids`` is the only inline list.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from modules.knowledge.ontology.model import frontmatter as _fm

IDENTITY_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Za-z0-9_][A-Za-z0-9_-]*)(?:/[A-Z][A-Z0-9]*(?:-[A-Za-z0-9_][A-Za-z0-9_-]*))*")
FIELDS = frozenset({"type", "repository", "path", "dir", "name", "label", "target_layer", "entity_ids"})
TYPES = ("parent", "child", "meta", "dependency")
LAYERS = ("enterprise", "business", "system", "application")
LINKS_FILENAME = "knowledge-links.yaml"


def link_scalar(value: str) -> str:
    value = value.strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("清单标量含控制字符")
    if value.startswith('"'):
        if re.search(r'\\(?![\\"])', value):
            raise ValueError("清单双引号只支持反斜杠和引号转义")
        parsed = _fm.scalar(value)
        if not isinstance(parsed, str):
            raise ValueError("清单字段必须为字符串")
        return parsed
    if value.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", value):
            raise ValueError("无效清单单引号")
        return value[1:-1].replace("''", "'")
    return value


def parse_entries(text: str) -> list[dict]:
    entries = []
    current = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or line.strip() in ("links:", "links: []"):
            continue
        first = re.fullmatch(r"\s*-\s+([a-z_]+):\s*(.*)", line)
        field = first or re.fullmatch(r"\s+([a-z_]+):\s*(.*)", line)
        if not field or (current is None and not first):
            raise ValueError("无效 knowledge-links 单行字段")
        if first:
            current = {}
            entries.append(current)
        key, value = field.groups()
        if key in current:
            raise ValueError(f"重复清单字段 {key}")
        current[key] = _fm.scalar(value) if key == "entity_ids" else link_scalar(value)
    for entry in entries:
        if entry.get("type") not in TYPES:
            raise ValueError("非法清单 type")
        if entry["type"] == "dependency":
            ids = entry.get("entity_ids")
            if (not isinstance(ids, list) or not ids
                    or any(not isinstance(x, str) or not IDENTITY_RE.fullmatch(x) for x in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError("dependency entity_ids 须为非空无重复的身份字符串行内列表")
            if entry.get("target_layer") not in LAYERS:
                raise ValueError("dependency target_layer 非法")
            if any(not entry.get(k) for k in ("repository", "path", "dir", "name")):
                raise ValueError("dependency 缺少 repository/path/dir/name")
    if sum(e["type"] == "parent" for e in entries) > 1:
        raise ValueError("联邦只能登记一个 parent")
    return entries


def render(entries: list[dict]) -> str:
    if not entries:
        return "links: []\n"
    result = ["# 知识库建联清单（由联邦写入工具维护）", "links:"]
    for entry in entries:
        result.append("  - type: " + entry["type"])
        for key, value in entry.items():
            if key == "type":
                continue
            if key not in FIELDS:
                raise ValueError("未知清单字段")
            if key == "entity_ids":
                encoded = "[" + ", ".join(json.dumps(v, ensure_ascii=False) for v in value) + "]"
            else:
                if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
                    raise ValueError("清单字段必须是无控制字符的单行字符串")
                encoded = json.dumps(value, ensure_ascii=False)
            result.append(f"    {key}: {encoded}")
    text = "\n".join(result) + "\n"
    parse_entries(text)
    return text


def read(path, maintenance: bool = False) -> list[dict]:
    """Strict read of the writable manifest subset."""
    path = Path(path)
    if not path.exists():
        return []
    if poll(path) != "file":
        raise ValueError(f"清单必须为普通文件: {path}")
    text = path.read_text(encoding="utf-8")
    return parse(text, maintenance=maintenance)


def poll(path):
    """Return ``file`` / ``absent`` / ``symlink`` without following links."""
    import stat
    path = Path(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "absent"
    if stat.S_ISLNK(info.st_mode):
        return "symlink"
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"目标不是普通文件或软链: {path}")
    return "file"


def parse(text: str, maintenance: bool = False) -> list[dict]:
    header = False
    empty = False
    indent = None
    field_indent = None
    rows = []
    row = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.fullmatch(r"links:\s*(\[\])?\s*(?:#.*)?", line):
            if header:
                raise ValueError("重复 links")
            header = True
            empty = "[]" in line
            continue
        if not header or empty:
            raise ValueError("清单缺少 links 或空列表后存在条目")
        first = re.fullmatch(r"( *)-( +)([a-z_]+):\s*(.*)", line)
        following = re.fullmatch(r"( +)([a-z_]+):\s*(.*)", line)
        if first:
            depth = len(first[1])
            indent = depth if indent is None else indent
            if depth != indent:
                raise ValueError("条目缩进不一致")
            field_indent = depth + 1 + len(first[2])
            key = first[3]
            row = {}
            rows.append(row)
        elif following and field_indent == len(following[1]):
            key = following[2]
        else:
            raise ValueError("清单结构或缩进不合法")
        if maintenance:
            if key in row:
                if key == "type":
                    raise ValueError("重复 type")
                row["_invalid"] = True
            if key not in FIELDS:
                row["_invalid"] = True
            value = first[4] if first else following[3]
            try:
                row[key] = link_scalar(value)
            except ValueError:
                if key == "type":
                    raise
                row["_invalid"] = True
        elif key not in FIELDS:
            raise ValueError(f"未知或旧清单字段: {key}")
    if not header:
        raise ValueError("缺少 links")
    if maintenance:
        if any(e.get("type") not in TYPES for e in rows):
            raise ValueError("非法清单 type")
        return rows
    entries = parse_entries(text)
    for e in entries:
        if not e.get("path"):
            raise ValueError("清单条目缺少 path")
        if e["type"] != "dependency" and any(k in e for k in ("entity_ids", "target_layer")):
            raise ValueError("消费字段只能用于 dependency")
    return entries


__all__ = [
    "FIELDS", "IDENTITY_RE", "LAYERS", "LINKS_FILENAME", "TYPES",
    "link_scalar", "parse", "parse_entries", "poll", "read", "render", "validate_paths",
]
