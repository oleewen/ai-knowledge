"""Overview logical model: three-column table, delta [A]/[U]/[D] and settlement.

Linked tables keep exact pending originals. An unmentioned item must
never be inferred as deleted. Reads are standalone; writes to facts require a
Governance gate result from the caller.
"""
from __future__ import annotations

import posixpath
import re
from urllib.parse import unquote
from dataclasses import dataclass, field
from typing import Iterable

DELTA_MARKERS = ("A", "U", "D")
ROW_RE = re.compile(r"^\s*\|\s*(?P<key>[^|]+?)\s*\|\s*(?P<text>[^|]*?)\s*\|\s*(?P<delta>[^|]*?)\s*\|\s*$")


class OverviewError(ValueError):
    """Overview content or delta state is malformed."""


@dataclass(frozen=True)
class OverviewItem:
    key: str
    text: str
    delta: tuple[str, ...] = ()
    settled: bool = False
    cell: str | None = None
    offset: int = 0

    def render(self) -> str:
        if self.cell is not None:
            raise OverviewError("链接表不能降级为标记表")
        marker = ""
        if not self.settled and self.delta:
            marker = " ".join(f"[{kind}]" for kind in self.delta)
        return f"| {self.key} | {self.text} | {marker} |"


@dataclass
class OverviewTable:
    items: list[OverviewItem] = field(default_factory=list)

    def by_key(self) -> dict[str, OverviewItem]:
        return {item.key: item for item in self.items}


HEADER = re.compile(r"^\s*\|\s*主标题\s*\|\s*副标题\s*\|[^|]+\|\s*$", re.M)
SEPARATOR = re.compile(r"(?:[ \t]*<br\s*/?>[ \t]*|[ \t]+(?=\[[AUD]\]))", re.I)


def linked(text: str) -> bool:
    return bool(HEADER.search(text))


def location(key: str) -> tuple[str, str]:
    """Compare links relative to the same overview, preserving source spelling."""
    path, _, anchor = key.partition("#")
    return posixpath.normpath(unquote(path)), unquote(anchor).strip().lower().replace(" ", "-")


def target(text: str, key: str) -> OverviewItem:
    rows = [row for row in parse_table(text).items if row.cell is not None and location(row.key) == location(key)]
    if len(rows) != 1:
        raise OverviewError(f"副标题链接缺失或重复: {key}")
    return rows[0]


def entries(row: OverviewItem) -> list[str]:
    if row.cell in ("", "—"):
        return []
    parts = SEPARATOR.split(row.cell)
    if any(not re.fullmatch(r"\[[AUD]\][ \t]+\S[^\r\n|]*", part) for part in parts):
        raise OverviewError("增量原文格式不明，需复核")
    return parts


def patch_cell(text: str, row: OverviewItem, value: str) -> str:
    return text[:row.offset] + value + text[row.offset + len(row.cell):]


def marked(text: str, default: str = "A") -> str:
    return text if re.match(r"\[[AUD]\]", text) else f"[{default}] {text}"


def append_entries(text: str, incoming: Iterable[tuple[str, str]]) -> tuple[str, list[str]]:
    review = set()
    for key, raw in incoming:
        row = target(text, key)
        prior = entries(row)
        if raw != raw.strip() or entries(OverviewItem(key, "", cell=raw)) != [raw]:
            raise OverviewError("须提供单条 A/U/D 原文")
        if raw in prior:
            continue
        if prior:
            review.add(key)
        text = patch_cell(text, row, (row.cell + "<br>" if prior else "") + raw)
    return text, sorted(review)


def remove_entries(text: str, key: str, selected: list[str]) -> str:
    row = target(text, key)
    pending = entries(row)
    if not selected or any(pending.count(item) != 1 for item in selected):
        raise OverviewError("结清原文缺失或重复")
    separators = [match.group() for match in SEPARATOR.finditer(row.cell)]
    result = ""
    for index, item in enumerate(pending):
        if item not in selected:
            result += (separators[index - 1] if result else "") + item
    return patch_cell(text, row, result or "—")


def project_snapshot(base: str | None, text: str, key: str, selected: list[str]) -> str:
    """Project only selected originals, even when the row first appears on disk."""
    row = target(text, key)
    if base and any(item.cell is not None and location(item.key) == location(key) for item in parse_table(base).items):
        prior = entries(target(base, key))
        if any(prior.count(item) > 1 for item in selected):
            raise OverviewError("起点原文重复")
        return append_entries(base, [(key, item) for item in selected])[0]

    # Copy the row shell, never its unselected entries or surrounding working text.
    projected = patch_cell(text, row, "<br>".join(selected))
    lines = projected.splitlines(keepends=True)
    index = projected[:row.offset].count("\n")
    head = next(i for i in range(index - 1, -1, -1) if HEADER.fullmatch(lines[i]))
    if index < head + 2 or not re.fullmatch(r"\s*\|[ :|\t-]+\|\s*", lines[head + 1]):
        raise OverviewError("缺少三列表分隔行")
    if base is None:
        return lines[head] + lines[head + 1] + lines[index]
    old = base.splitlines(keepends=True)
    matches = [i for i, line in enumerate(old) if line.strip() == lines[head].strip()]
    if len(matches) != 1 or not re.fullmatch(r"\s*\|[ :|\t-]+\|\s*", old[matches[0] + 1]):
        raise OverviewError("无法定位起点表格")
    end = matches[0] + 2
    while end < len(old) and old[end].lstrip().startswith("|"):
        end += 1
    newline = "\r\n" if old[matches[0]].endswith("\r\n") else "\n"
    if not old[end - 1].endswith("\n"):
        old[end - 1] += newline
    old.insert(end, lines[index].rstrip("\r\n") + newline)
    return "".join(old)


def parse_table(text: str) -> OverviewTable:
    """Parse the three-column overview table; ignore separators and blank rows."""
    items: list[OverviewItem] = []
    if linked(text):
        active = False
        offset = 0
        fence = None
        for line in text.splitlines(keepends=True):
            start = offset
            offset += len(line)
            if line.lstrip().startswith(("```", "~~~")):
                fence = None if fence else line.lstrip()[:3]
            if fence or not line.lstrip().startswith("|"):
                active = False
                continue
            if HEADER.fullmatch(line):
                active = True
                continue
            match = ROW_RE.match(line)
            if not active or not match:
                continue
            link = re.fullmatch(r"\[[^\]]+\]\(([^#()\s]+#[^#()\s]+)\)", match["text"])
            if link and location(link[1])[0].endswith(".md"):
                cell = match["delta"]
                items.append(OverviewItem(link[1], match["text"], tuple(re.findall(r"\[([AUD])\]", cell)),
                                          cell=cell, offset=start + match.start("delta")))
        return OverviewTable(items)
    for line in text.splitlines():
        if not line.strip() or re.fullmatch(r"\|?\s*:?-{2,}.*", line.strip()):
            continue
        match = ROW_RE.match(line)
        if not match:
            continue
        key = match.group("key").strip()
        if key in {"要点", "key", "item"}:
            continue
        delta_raw = match.group("delta").strip()
        markers = tuple(dict.fromkeys(re.findall(r"\[([AUD])\]", delta_raw)))
        items.append(OverviewItem(key=key, text=match.group("text").strip(), delta=markers))
    return OverviewTable(items)


def render_table(table: OverviewTable) -> str:
    lines = ["| 要点 | 说明 | 待归档 |", "| --- | --- | --- |"]
    lines.extend(item.render() for item in table.items)
    return "\n".join(lines) + "\n"


def replace_table(text: str, table: OverviewTable) -> str:
    """Replace only the overview points table; keep prefix and trailing human text."""
    if linked(text):
        raise OverviewError("链接表仅允许逐条修改")
    rendered = render_table(table)
    marker = "| 要点 |"
    start = text.find(marker)
    if start < 0:
        return text.rstrip() + "\n\n" + rendered
    rest = text[start:]
    lines = rest.splitlines(keepends=True)
    consumed = 0
    seen_row = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|"):
            consumed += len(line)
            seen_row = True
            continue
        if not seen_row:
            consumed += len(line)
            continue
        break
    suffix = rest[consumed:]
    return text[:start] + rendered + suffix


def merge_delta(existing: Iterable[OverviewItem], incoming: Iterable[OverviewItem]) -> OverviewTable:
    """Merge new [A]/[U]/[D] items without inferring deletion of unmentioned rows."""
    table = {}
    for item in existing:
        if item.cell is not None:
            raise OverviewError("链接表须追加原文")
        table[item.key] = item
    for item in incoming:
        if item.cell is not None:
            raise OverviewError("链接表须追加原文")
        for kind in item.delta:
            if kind not in DELTA_MARKERS:
                raise OverviewError(f"未知 delta 标记: {kind!r}")
        if not item.delta:
            raise OverviewError("新增/更新条目须带 [A]/[U]/[D] 之一")
        prior = table.get(item.key)
        if prior is None:
            table[item.key] = OverviewItem(item.key, item.text, tuple(dict.fromkeys(item.delta)))
        else:
            markers = tuple(dict.fromkeys((*prior.delta, *item.delta)))
            table[item.key] = OverviewItem(item.key, item.text, markers)
    return OverviewTable(list(table.values()))


def settle(table: OverviewTable, keys: Iterable[str], *, verified: bool) -> OverviewTable:
    """Settle the [A]/[U]/[D] state for the verified keys only (never others)."""
    if not verified:
        raise OverviewError("结清需要章节验收结论")
    if any(row.cell is not None for row in table.items):
        raise OverviewError("链接表须按计划逐条结清")
    wanted = set(keys)
    out: list[OverviewItem] = []
    for item in table.items:
        if item.key in wanted:
            out.append(OverviewItem(item.key, item.text, (), settled=True))
        else:
            out.append(item)
    return OverviewTable(out)


def unsettled(table: OverviewTable) -> tuple[str, ...]:
    return tuple(item.key for item in table.items if item.delta and not item.settled)


KEYWORD_BLOCK_RE = re.compile(
    r"^###[ \t]+文档关键词[ \t]*\n\s*```yaml[ \t]*\n"
    r"keywords:[ \t]*\n(?P<keywords>(?:[ \t]*-[ \t]+[^\n]+\n)*)"
    r"(?:ignores:[ \t]*\n(?P<ignores>(?:[ \t]*-[ \t]+[^\n]+\n)*))?"
    r"\s*```[^\S\n]*\n?",
    re.MULTILINE,
)
_VOCAB_RE = KEYWORD_BLOCK_RE


def _yaml_list(block: str | None) -> tuple[str, ...]:
    if not block:
        return ()
    items = []
    for line in block.splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            items.append(stripped[2:].strip())
    return tuple(items)


def read_vocabulary(text: str) -> dict[str, tuple[str, ...]]:
    """Read overview keyword appendix without requiring the Tag package."""
    match = _VOCAB_RE.search((text or "").replace("\r\n", "\n"))
    if not match:
        return {"keywords": (), "ignores": ()}
    return {
        "keywords": _yaml_list(match.group("keywords")),
        "ignores": _yaml_list(match.group("ignores")),
    }


__all__ = [
    "append_entries",
    "entries",
    "linked",
    "location",
    "marked",
    "project_snapshot",
    "remove_entries",
    "target",
    "DELTA_MARKERS",
    "KEYWORD_BLOCK_RE",
    "OverviewError",
    "OverviewItem",
    "OverviewTable",
    "merge_delta",
    "parse_table",
    "read_vocabulary",
    "render_table",
    "replace_table",
    "settle",
    "unsettled",
]
