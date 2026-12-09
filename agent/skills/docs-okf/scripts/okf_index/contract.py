"""Post-build contract synchronization for the docs-okf wrapper.

The SQLite database is a derived query index.  This module keeps the two
human-facing corroboration surfaces in sync without taking ownership of their
main content:

* ``INDEX-GUIDE.md`` receives one ``okf`` status block inside its index-boundary
  section.
* ``AGENTS.md`` receives one stable docs-okf priority block under its work
  conventions section.

Markdown remains the fact source.  The helper never rewrites unrelated text and
never touches an ambiguous marker block.
"""

from __future__ import annotations

import os
import re
import sqlite3
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from okf_index.config import IndexConfig
from okf_index.db import BuildResult
from okf_index.graph import GraphBuild

GUIDE_BEGIN = "<!-- okf:begin -->"
GUIDE_END = "<!-- okf:end -->"
AGENTS_BEGIN = "<!-- docs-okf:agents:begin -->"
AGENTS_END = "<!-- docs-okf:agents:end -->"

_ENTITY_BEGIN = "<!-- docs-build:entity-index:begin -->"
_AGENTS_SECTION_RE = re.compile(r"^(#{3})\s+工作约定\s*$", re.MULTILINE)
_GUIDE_SECTION_RE = re.compile(r"^(#{2})\s+.*索引边界\s*$", re.MULTILINE)
_ENTITY_NAV_RE = re.compile(r"^###\s+(?:3\.2|4\.5)\b", re.MULTILINE)
_ENTITY_SECTION_RE = re.compile(r"^(#{2,3})\s+实体\s*$", re.MULTILINE)
_HEADING_RE = re.compile(r"^(#{1,6})\s+", re.MULTILINE)
_TABLE_SEPARATOR_RE = re.compile(r"^:?-{3,}:?$")


class ContractError(ValueError):
    """Raised when the target contract cannot be synchronized safely."""


@dataclass(frozen=True)
class LedgerDiff:
    missing: list[str]
    extra: list[str]
    checked: int

    @property
    def status(self) -> str:
        return "PASS" if not self.missing and not self.extra else "WARN"


def _newline_for(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _render(block: str, newline: str) -> str:
    return block.strip("\n").replace("\n", newline)


def _atomic_write_text(path: Path, text: str) -> None:
    """Write text atomically, preserving the existing file mode when possible."""

    mode = None
    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
    fd, name = tempfile.mkstemp(prefix=".%s." % path.name, dir=str(path.parent))
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _section_bounds(text: str, match: re.Match[str]) -> tuple[int, int]:
    level = len(match.group(1))
    end = len(text)
    for candidate in _HEADING_RE.finditer(text, match.end()):
        if len(candidate.group(1)) <= level:
            end = candidate.start()
            break
    return match.start(), end


def _marker_span(text: str, begin: str, end: str, label: str) -> Optional[tuple[int, int]]:
    begins = list(re.finditer(re.escape(begin), text))
    ends = list(re.finditer(re.escape(end), text))
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or begins[0].start() >= ends[0].start():
        raise ContractError("%s 标记残缺或重复" % label)
    return begins[0].start(), ends[0].end()


def _insert_block(
    text: str,
    block: str,
    section_re: re.Pattern[str],
    section_name: str,
) -> str:
    match = section_re.search(text)
    if match is None:
        raise ContractError("%s 段缺失" % section_name)
    newline = _newline_for(text)
    _start, end = _section_bounds(text, match)
    insert_at = end
    while insert_at > match.end() and text[insert_at - 1] in "\r\n":
        insert_at -= 1
    prefix = text[:insert_at].rstrip("\r\n")
    suffix = text[insert_at:].lstrip("\r\n")
    rendered = _render(block, newline)
    if suffix:
        return prefix + newline * 2 + rendered + newline * 2 + suffix
    return prefix + newline * 2 + rendered + newline


def _replace_or_insert(
    text: str,
    begin: str,
    end: str,
    block: str,
    section_re: re.Pattern[str],
    section_name: str,
    label: str,
) -> str:
    span = _marker_span(text, begin, end, label)
    rendered = _render(block, _newline_for(text))
    if span is None:
        return _insert_block(text, block, section_re, section_name)
    return text[: span[0]] + rendered + text[span[1] :]


def _insert_agents_block(text: str, block: str) -> str:
    """Insert the docs-okf rule immediately after the OKF RAG bullet.

    Existing target repositories may not have an OKF RAG bullet.  In that case
    the block is inserted at the end of the work-conventions section.
    """

    match = _AGENTS_SECTION_RE.search(text)
    if match is None:
        raise ContractError("工作约定 段缺失")
    _start, end = _section_bounds(text, match)
    section = text[match.end() : end]
    lines = section.splitlines(keepends=True)
    offset = match.end()
    anchor_index: Optional[int] = None
    for index, line in enumerate(lines):
        if "OKF RAG" in line:
            anchor_index = index
            break
    if anchor_index is not None:
        insert_at = offset + sum(len(line) for line in lines[: anchor_index + 1])
        for index in range(anchor_index + 1, len(lines)):
            if re.match(r"^\s*-\s+", lines[index]) or re.match(r"^#{1,6}\s+", lines[index]):
                insert_at = offset + sum(len(line) for line in lines[:index])
                break
        else:
            insert_at = end
            while insert_at > match.end() and text[insert_at - 1] in "\r\n":
                insert_at -= 1
        newline = _newline_for(text)
        prefix = text[:insert_at].rstrip("\r\n")
        suffix = text[insert_at:].lstrip("\r\n")
        rendered = _render(block, newline)
        if suffix:
            return prefix + newline * 2 + rendered + newline * 2 + suffix
        return prefix + newline * 2 + rendered + newline
    return _insert_block(text, block, _AGENTS_SECTION_RE, "工作约定")


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _built_at(config: IndexConfig) -> str:
    connection = sqlite3.connect(str(config.index_db))
    try:
        row = connection.execute("SELECT built_at FROM meta").fetchone()
        if row is None or not row[0]:
            raise ContractError("索引缺少 built_at")
        return str(row[0])
    finally:
        connection.close()


def _table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return []
    if stripped.endswith("|"):
        stripped = stripped[1:-1]
    else:
        stripped = stripped[1:]
    return [cell.strip() for cell in stripped.split("|")]


def _clean_id(cell: str) -> str:
    value = cell.strip()
    link = re.fullmatch(r"\[([^\]]+)\]\([^)]+\)", value)
    if link:
        value = link.group(1)
    return value.strip().strip("`* ")


def _ledger_ids_from_text(text: str) -> set[str]:
    ids: set[str] = set()
    for match in _ENTITY_SECTION_RE.finditer(text):
        _start, end = _section_bounds(text, match)
        section = text[match.end() : end]
        lines = section.splitlines()
        id_index: Optional[int] = None
        data_start: Optional[int] = None
        for index, line in enumerate(lines):
            cells = _table_cells(line)
            if not cells:
                continue
            normalized = [cell.strip().strip("`").upper() for cell in cells]
            if "ID" in normalized:
                id_index = normalized.index("ID")
                data_start = index + 1
                break
        if id_index is None or data_start is None:
            continue
        in_table = False
        for line in lines[data_start:]:
            cells = _table_cells(line)
            if not cells:
                if in_table:
                    break
                continue
            if all(_TABLE_SEPARATOR_RE.match(cell.replace(" ", "")) for cell in cells if cell):
                in_table = True
                continue
            if id_index >= len(cells):
                if in_table:
                    break
                continue
            if cells[id_index].strip().upper() == "ID":
                continue
            in_table = True
            entity_id = _clean_id(cells[id_index])
            if entity_id:
                ids.add(entity_id)
    return ids


def ledger_ids(config: IndexConfig) -> set[str]:
    """Read local entity IDs from perspective README entity tables."""

    ids: set[str] = set()
    for path in sorted(config.knowledge_root.rglob("README.md")):
        if path.is_symlink():
            continue
        relative = path.relative_to(config.knowledge_root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        ids.update(_ledger_ids_from_text(text))
    return ids


def _local_entity_ids(graph: GraphBuild, layer: str) -> set[str]:
    prefix = layer + ":"
    return {
        row.id
        for row in graph.entities
        if row.node_key.startswith(prefix) and row.id
    }


def _compare_ledger(config: IndexConfig, graph: GraphBuild) -> LedgerDiff:
    ledger = ledger_ids(config)
    local = _local_entity_ids(graph, config.layer)
    return LedgerDiff(
        missing=sorted(ledger - local),
        extra=sorted(local - ledger),
        checked=len(ledger),
    )


def _has_entity_nav(text: str) -> bool:
    return _ENTITY_BEGIN in text or bool(_ENTITY_NAV_RE.search(text))


def _has_index_boundary(text: str) -> bool:
    return bool(_GUIDE_SECTION_RE.search(text))


def _render_guide_block(
    config: IndexConfig,
    result: BuildResult,
    built_at: str,
    ledger: LedgerDiff,
    graph: GraphBuild,
) -> str:
    if ledger.missing or ledger.extra:
        difference = "missing=%d; extra=%d" % (len(ledger.missing), len(ledger.extra))
    else:
        difference = "0"
    return "\n".join(
        [
            GUIDE_BEGIN,
            "> **OKF 派生索引**：由 `docs-okf build` 维护，不是事实源。",
            ">",
            "> | 项 | 值 |",
            "> | --- | --- |",
            "> | knowledge | `%s` |" % _relative(config.knowledge_root, config.repo),
            "> | built_at | `%s` |" % built_at,
            "> | documents / concepts / entities / edges | `%d / %d / %d / %d` |"
            % (result.documents, result.concepts, result.entities, len(graph.relations)),
            "> | index | `%s` |" % _relative(config.index_db, config.repo),
            "> | 台账差异 | `%s` |" % difference,
            "> | 佐证状态 | `%s` |" % ledger.status,
            GUIDE_END,
        ]
    )


def _render_agents_block() -> str:
    return "\n".join(
        [
            AGENTS_BEGIN,
            "- **OKF 派生索引优先**：跨文档检索、实体关系、影响面、路径和统计查询，先用 `/docs-okf`；目录范围与所有权先读 `INDEX-GUIDE.md`，其 `okf` 状态块提供佐证。",
            "- **事实回读与重建**：索引只做定位，事实必须回读 Markdown；索引缺失或知识正文写入后，先运行 `/docs-okf build`。",
            AGENTS_END,
        ]
    )


def _sync_index_guide(
    config: IndexConfig,
    result: BuildResult,
    graph: GraphBuild,
    ledger: LedgerDiff,
) -> dict:
    path = config.doc_root / "INDEX-GUIDE.md"
    if not path.is_file():
        raise ContractError("缺少 INDEX-GUIDE.md: %s；请先运行 docs-indexing" % _relative(path, config.repo))
    if path.is_symlink():
        raise ContractError("INDEX-GUIDE.md 是软链，拒绝写入: %s" % _relative(path, config.repo))
    text = path.read_text(encoding="utf-8")
    if not _has_index_boundary(text):
        raise ContractError("INDEX-GUIDE.md 缺少“索引边界”段；请先运行 docs-indexing")
    if not _has_entity_nav(text):
        raise ContractError("INDEX-GUIDE.md 缺少实体导航块（### 3.2 或 docs-build 标记）；请先运行 docs-build")
    built_at = _built_at(config)
    block = _render_guide_block(config, result, built_at, ledger, graph)
    updated = _replace_or_insert(
        text,
        GUIDE_BEGIN,
        GUIDE_END,
        block,
        _GUIDE_SECTION_RE,
        "索引边界",
        "okf",
    )
    if updated != text:
        _atomic_write_text(path, updated)
    return {"status": "PASS", "path": _relative(path, config.repo)}


def _sync_agents(config: IndexConfig) -> dict:
    path = config.repo / "AGENTS.md"
    path_value = _relative(path, config.repo)
    if not path.is_file():
        return {"status": "WARN", "path": path_value, "reason": "AGENTS.md 缺失"}
    if path.is_symlink():
        return {"status": "WARN", "path": path_value, "reason": "AGENTS.md 是软链，拒绝写入"}
    try:
        text = path.read_text(encoding="utf-8")
        span = _marker_span(text, AGENTS_BEGIN, AGENTS_END, "docs-okf:agents")
        rendered = _render(_render_agents_block(), _newline_for(text))
        if span is None:
            updated = _insert_agents_block(text, _render_agents_block())
        else:
            updated = text[: span[0]] + rendered + text[span[1] :]
        if updated != text:
            _atomic_write_text(path, updated)
        return {"status": "PASS", "path": path_value}
    except (ContractError, OSError) as exc:
        return {"status": "WARN", "path": path_value, "reason": str(exc)}


def sync_build_contract(
    config: IndexConfig,
    result: BuildResult,
    graph: GraphBuild,
) -> dict:
    """Synchronize INDEX-GUIDE and AGENTS while keeping the index rebuildable."""

    ledger = _compare_ledger(config, graph)
    index_guide = _sync_index_guide(config, result, graph, ledger)
    agents = _sync_agents(config)
    warnings: list[str] = []
    if ledger.status == "WARN":
        warnings.append(
            "实体台账差异: missing=%s; extra=%s"
            % (", ".join(ledger.missing) or "-", ", ".join(ledger.extra) or "-")
        )
    if agents.get("reason"):
        warnings.append("AGENTS 未同步: %s" % agents["reason"])
    return {
        "index_guide": index_guide,
        "ledger": {
            "status": ledger.status,
            "checked": ledger.checked,
            "missing": ledger.missing,
            "extra": ledger.extra,
        },
        "agents": agents,
        "warnings": warnings,
    }
