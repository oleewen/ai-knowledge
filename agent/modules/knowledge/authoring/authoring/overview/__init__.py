"""Overview logical model: three-column table, delta [A]/[U]/[D] and settlement.

Third column holds only pending-archive markers; an unmentioned item must
never be inferred as deleted. Reads are standalone; writes to facts require a
Governance gate result from the caller.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Sequence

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

    def render(self) -> str:
        marker = ""
        if not self.settled and self.delta:
            marker = " ".join(f"[{kind}]" for kind in self.delta)
        return f"| {self.key} | {self.text} | {marker} |"


@dataclass
class OverviewTable:
    items: list[OverviewItem] = field(default_factory=list)

    def by_key(self) -> dict[str, OverviewItem]:
        return {item.key: item for item in self.items}


def parse_table(text: str) -> OverviewTable:
    """Parse the three-column overview table; ignore separators and blank rows."""
    items: list[OverviewItem] = []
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


def merge_delta(existing: Iterable[OverviewItem], incoming: Iterable[OverviewItem]) -> OverviewTable:
    """Merge new [A]/[U]/[D] items without inferring deletion of unmentioned rows."""
    table = {item.key: item for item in existing}
    for item in incoming:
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


__all__ = [
    "DELTA_MARKERS",
    "OverviewError",
    "OverviewItem",
    "OverviewTable",
    "merge_delta",
    "parse_table",
    "render_table",
    "settle",
    "unsettled",
]
