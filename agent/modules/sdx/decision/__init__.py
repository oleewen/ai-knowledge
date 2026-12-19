"""SDX decision: ADR lifecycle, supersede chains and CONTEXT.md rebuild.

The ADR body is authoritative; ``CONTEXT.md`` is derived. Renumbering, a parse
failure or an incomplete scan blocks any overwrite. New proposals take effect
only after explicit approval; parallel Accepted records on the same topic are
never created silently. Supersession is acyclic and keeps history.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import stat
from tempfile import NamedTemporaryFile
from dataclasses import dataclass
from datetime import datetime
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ADR_NAME = re.compile(r"ADR-(?P<num>[0-9]{3,})(?P<slug>(?:-[A-Za-z0-9][A-Za-z0-9_-]*)*)\.md")
ADR_ID = re.compile(r"ADR-[0-9]{3,}")
ADR_REF = re.compile(r"(?<![A-Za-z0-9_-])ADR-[0-9]{3,}(?![0-9])")
LIFECYCLE_STATES = ("Proposed", "Accepted", "Rejected", "Withdrawn", "Deprecated", "Superseded")
TRANSITIONS = {
    "Proposed": {"Accepted", "Rejected", "Withdrawn"},
    "Accepted": {"Deprecated", "Superseded"},
    "Rejected": {"Superseded"},
    "Withdrawn": set(),
    "Deprecated": {"Superseded"},
    "Superseded": set(),
}


class DecisionError(ValueError):
    """ADR numbering, lifecycle, chain or CONTEXT input is invalid."""


@dataclass(frozen=True)
class Approval:
    """Record supplied by the caller after explicit approval of one subject."""

    subject: str
    approver: str
    approved_at: datetime
    basis: str

    def require(self, subject: str) -> None:
        if (self.subject != subject or not self.approver.strip() or not self.basis.strip()
                or self.approved_at.utcoffset() is None):
            raise DecisionError(f"缺少与当前操作匹配的明确批准: {subject}")


def transition_subject(adr: ADR, target: str, *, content: bytes) -> str:
    snapshot = json.dumps(adr.to_dict(), ensure_ascii=False, sort_keys=True)
    digest = sha256(snapshot.encode("utf-8") + b"\0" + content).hexdigest()
    return f"{adr.library}/{adr.identity}:{adr.status}->{target}:{digest}"


def approve_transition(
    adr: ADR, target: str, *, content: bytes, approval: Approval | None = None,
) -> str:
    """Validate an ADR transition against the confirmed decision snapshot."""
    if target in {"Accepted", "Superseded"}:
        if approval is None:
            raise DecisionError(f"ADR 状态转换需要明确批准: {adr.key}")
        approval.require(transition_subject(adr, target, content=content))
    return _validate_transition(adr.status, target)


@dataclass(frozen=True)
class ADR:
    number: int
    slug: str
    title: str
    status: str
    scope: str = ""
    supersedes: tuple[int, ...] = ()
    library: str = ""

    @property
    def identity(self) -> str:
        return f"ADR-{self.number:03d}"

    @property
    def key(self) -> tuple[str, str]:
        return self.library, self.identity

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.identity,
            "slug": self.slug,
            "title": self.title,
            "status": self.status,
            "scope": self.scope,
            "supersedes": list(self.supersedes),
            "library": self.library,
        }


def parse_adr_filename(name: str) -> tuple[int, str]:
    """Parse ``ADR-{序号}-{短标题}.md``; the number is at least three digits."""
    match = ADR_NAME.fullmatch(name)
    if not match:
        raise DecisionError(f"ADR 文件名非法: {name}")
    slug = match.group("slug") or ""
    return int(match.group("num")), slug.lstrip("-")


def next_number(adrs: Iterable[ADR], *, scope: str = "") -> int:
    """Next non-reused number within a library/scope (never reordered)."""
    numbers = [adr.number for adr in adrs if not scope or adr.scope == scope]
    return (max(numbers) + 1) if numbers else 1


def _validate_transition(current: str, nxt: str) -> str:
    """Proposed→Accepted/Rejected/Withdrawn; Accepted→Deprecated/Superseded; Deprecated→Superseded."""
    if current not in LIFECYCLE_STATES or nxt not in LIFECYCLE_STATES:
        raise DecisionError(f"未知 ADR 状态: {current!r} → {nxt!r}")
    allowed = TRANSITIONS.get(current, set())
    if nxt not in allowed:
        raise DecisionError(f"非法 ADR 状态转换: {current} → {nxt}")
    return nxt


def supersede_graph(adrs: Iterable[ADR]) -> dict[int, list[int]]:
    adrs = list(adrs)
    if len(distinguish_library(adrs)) > 1:
        raise DecisionError("替代图须按归属库构建")
    graph: dict[int, list[int]] = {}
    for adr in adrs:
        graph.setdefault(adr.number, [])
        for target in adr.supersedes:
            graph[adr.number].append(int(target))
    return graph


def _cycles(graph: Mapping[int, Sequence[int]]) -> list[list[int]]:
    found: list[list[int]] = []
    state: dict[int, int] = {}
    stack: list[int] = []

    def visit(node: int):
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, ()):
            if state.get(nxt, 0) == 0:
                visit(nxt)
            elif state.get(nxt) == 1:
                start = stack.index(nxt)
                found.append(stack[start:] + [nxt])
        stack.pop()
        state[node] = 2

    for node in graph:
        if state.get(node, 0) == 0:
            visit(node)
    return found


def validate_supersede_chains(adrs: Iterable[ADR]) -> list[ADR]:
    """Supersession must reference existing ADRs and never form a cycle."""
    adrs = list(adrs)
    for group in distinguish_library(adrs).values():
        known = {adr.number for adr in group}
        for adr in group:
            for target in adr.supersedes:
                if target not in known:
                    raise DecisionError(f"{adr.key} 替代目标不存在: ADR-{target:03d}")
        cycles = _cycles(supersede_graph(group))
        if cycles:
            chain = "/".join(f"ADR-{number:03d}" for number in cycles[0])
            raise DecisionError(f"替代环: {chain}")
    return adrs


def distinguish_library(adrs: Iterable[ADR]) -> dict[str, list[ADR]]:
    """Group ADRs by library and reject duplicate numbers within each library."""
    grouped: dict[str, list[ADR]] = {}
    seen: set[tuple[str, str]] = set()
    for adr in adrs:
        if adr.key in seen:
            raise DecisionError(f"同库同号冲突: {adr.key}")
        seen.add(adr.key)
        grouped.setdefault(adr.library, []).append(adr)
    return grouped


def find_conflicts(adrs: Iterable[ADR]) -> list[tuple[ADR, ADR]]:
    """Two live Accepted records on the same topic conflict and must be adjudicated."""
    live = [adr for adr in adrs if adr.status == "Accepted"]
    by_topic: dict[tuple[str, str], list[ADR]] = {}
    for adr in live:
        topic = adr.slug or adr.title
        by_topic.setdefault((adr.library, topic), []).append(adr)
    return [(group[i], group[j]) for group in by_topic.values() if len(group) > 1
            for i in range(len(group)) for j in range(i + 1, len(group))]


# --- CONTEXT.md rebuild ---

CONTEXT_COLUMNS = ("分类", "决策编号", "决策要点", "状态", "适用范围", "SSOT", "替代关系", "ADR锚点")


def _adr_body(text: str, name: str) -> dict[str, Any]:
    """Read one ADR body: status line, decision line and scope line."""
    status = ""
    decision = ""
    scope = ""
    source = ""
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        heading = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if heading:
            section = heading.group(1)
            continue
        if section.startswith("状态") and not status:
            status = line.lstrip("-* ").strip()
        elif section.startswith("决策") and not decision:
            decision = line.lstrip("-* ").strip()
        elif section in {"主要来源", "SSOT"} and not source:
            source = line.lstrip("-* ").strip()
        elif section.startswith("上下文") and not scope and line.startswith("- "):
            scope = line[2:].strip()
    states = "|".join(LIFECYCLE_STATES)
    match = re.search(rf"(?:^|[(（])({states})(?=$|[ )）])", status)
    if not match or not decision:
        raise DecisionError(f"{name}: 缺少合法状态或决策正文")
    return {
        "status": match.group(1),
        "decision": decision,
        "scope": scope,
        "source": source,
        "replacements": tuple(ADR_REF.findall(status)) if match.group(1) == "Superseded" else (),
    }


def rebuild_context(entries: Sequence[tuple[str, str]], *, library: str = "") -> str:
    """Rebuild ``CONTEXT.md`` from ``(filename, body)`` pairs without renumbering.

    Use preview_context for filesystem input and completeness checks.
    Entries keep their original numbering and are sorted by it.
    """
    rows: list[dict[str, Any]] = []
    graph: dict[int, list[int]] = {}
    for name, body in entries:
        number, slug = parse_adr_filename(name)
        if number in graph:
            raise DecisionError(f"CONTEXT 重建重号: ADR-{number:03d}")
        info = _adr_body(body, name)
        graph[number] = [int(identifier[4:]) for identifier in info["replacements"]]
        rows.append({
            "number": number,
            "identity": f"ADR-{number:03d}",
            "slug": slug,
            "status": info["status"],
            "decision": info["decision"],
            "scope": info["scope"],
            "replacements": ", ".join(info["replacements"]),
            "link": name,
            "source": info["source"],
        })
    missing = {target for targets in graph.values() for target in targets} - graph.keys()
    if missing:
        raise DecisionError("替代目标不存在: " + ", ".join(f"ADR-{n:03d}" for n in sorted(missing)))
    if _cycles(graph):
        raise DecisionError("ADR 正文包含替代环")
    conflicts = find_conflicts([
        ADR(row["number"], row["slug"], row["decision"], row["status"], library=library)
        for row in rows
    ])
    if conflicts:
        first, second = conflicts[0]
        raise DecisionError(f"同主题决策冲突: {first.identity} / {second.identity}")
    rows.sort(key=lambda item: item["number"])
    lines = ["# ADR 决策台账", ""]
    lines.append("| " + " | ".join(CONTEXT_COLUMNS) + " |")
    lines.append("| " + " | ".join("---" for _ in CONTEXT_COLUMNS) + " |")
    for row in rows:
        lines.append(
            f"| {row['slug'] or '-'} | {row['identity']} | {_table_cell(row['decision'])} | "
            f"{row['status']} | {_table_cell(row['scope'])} | {_table_cell(row['source'])} | "
            f"{row['replacements'] or '-'} | [{row['link']}]({row['link']}) |"
        )
    return "\n".join(lines) + "\n"


def _table_cell(value: str) -> str:
    return (value or "-").replace("|", r"\|").replace("\n", " ")


@dataclass(frozen=True)
class ContextPreview:
    directory: Path
    library: str
    previous: str | None
    rendered: str
    entries: tuple[tuple[str, str], ...]

    @property
    def subject(self) -> str:
        payload = json.dumps([self.previous, self.rendered, self.entries], ensure_ascii=False)
        digest = sha256(payload.encode("utf-8")).hexdigest()
        return f"context:{self.library}:{self.directory}:{digest}"

    @property
    def diff(self) -> str:
        return "".join(unified_diff(
            (self.previous or "").splitlines(keepends=True),
            self.rendered.splitlines(keepends=True),
            fromfile="CONTEXT.md", tofile="CONTEXT.md (preview)",
        ))


def _merge_context(previous: str, rendered: str) -> str:
    lines = previous.splitlines(keepends=True)
    headers = [i for i, line in enumerate(lines) if line.lstrip().startswith("|")
               and {"决策编号", "ADR锚点"} <= {cell.strip() for cell in line.split("|")}]
    if len(headers) != 1:
        raise DecisionError("无法唯一定位现有 CONTEXT 决策表")
    start = headers[0]
    end = start + 1
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    return "".join(lines[:start]) + rendered.split("\n\n", 1)[1] + "".join(lines[end:])


def plan_context(directory: Path, *, library: str) -> ContextPreview:
    """Capture all sources and the current ledger for explicit review."""
    directory = Path(directory).resolve()
    if not library.strip():
        raise DecisionError("CONTEXT 重建须指定归属库")
    try:
        names = sorted(item for item in directory.iterdir()
                       if item.name.startswith("ADR-") and item.suffix == ".md")
        if any(not stat.S_ISREG(item.lstat().st_mode) for item in names):
            raise DecisionError("无法完整读取 ADR 来源: 来源须为普通文件")
        entries = tuple((item.name, item.read_bytes().decode("utf-8")) for item in names)
        ledger = directory / "CONTEXT.md"
        try:
            ledger_stat = ledger.lstat()
        except FileNotFoundError:
            previous = None
        else:
            if not stat.S_ISREG(ledger_stat.st_mode):
                raise DecisionError("CONTEXT 须为普通文件")
            previous = ledger.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise DecisionError(f"无法完整读取 ADR 来源: {exc}") from exc
    rendered = rebuild_context(entries, library=library)
    if previous is not None:
        available = {parse_adr_filename(name)[0] for name, _ in entries}
        missing = {int(identifier[4:]) for identifier in ADR_REF.findall(previous)} - available
        if missing:
            raise DecisionError(f"台账仍引用缺失的 ADR: {sorted(missing)}")
        rendered = _merge_context(previous, rendered)
    return ContextPreview(directory, library, previous, rendered, entries)


def preview_context(directory: Path, *, library: str) -> str:
    return plan_context(directory, library=library).rendered


def apply_context(preview: ContextPreview, *, approval: Approval) -> bool:
    """Apply precisely the reviewed diff after rechecking all inputs."""
    approval.require(preview.subject)
    directory_fd = os.open(preview.directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        return _apply_context_locked(preview)
    finally:
        os.close(directory_fd)


def _apply_context_locked(preview: ContextPreview) -> bool:
    ledger = preview.directory / "CONTEXT.md"
    with NamedTemporaryFile(dir=preview.directory, delete=False) as staging:
        staged = Path(staging.name)
        try:
            staging.write(preview.rendered.encode("utf-8"))
            staging.flush()
            os.fsync(staging.fileno())
            if plan_context(preview.directory, library=preview.library) != preview:
                raise DecisionError("ADR 来源或 CONTEXT 已变化，须重新预览和批准")
            if preview.previous == preview.rendered:
                return False
            if preview.previous is not None:
                staged.chmod(stat.S_IMODE(ledger.lstat().st_mode))
                os.replace(staged, ledger)
            else:
                os.link(staged, ledger)
            return True
        finally:
            staged.unlink(missing_ok=True)


def require_accepted(directory: Path, identity: str, *, library: str) -> None:
    """Check a stage's concrete ADR dependency against its registered body."""
    if not ADR_ID.fullmatch(identity):
        raise DecisionError(f"非法或未决 ADR 引用: {identity}")
    if not library.strip():
        raise DecisionError("ADR 引用须指定归属库")
    number = int(identity[4:])
    try:
        candidates = {path: match for path in Path(directory).iterdir()
                      if (match := ADR_NAME.fullmatch(path.name))}
        paths = [path for path, match in candidates.items() if int(match["num"]) == number]
        if len(paths) != 1:
            raise DecisionError(f"无法唯一核实 ADR: {library}/{identity}")
        path = paths[0]
        ledger = Path(directory) / "CONTEXT.md"
        if not all(stat.S_ISREG(item.lstat().st_mode) for item in (path, ledger)):
            raise DecisionError(f"ADR 正文及台账须为普通文件: {library}/{identity}")
        body = _adr_body(path.read_bytes().decode("utf-8"), path.name)
        context = ledger.read_bytes().decode("utf-8")
        slug = candidates[path]["slug"]
        for other, match in candidates.items():
            if other == path or not slug or match["slug"] != slug:
                continue
            if not stat.S_ISREG(other.lstat().st_mode):
                raise DecisionError(f"无法核实同主题 ADR: {other.name}")
            if body["status"] == "Accepted" and _adr_body(other.read_bytes().decode("utf-8"), other.name)["status"] == "Accepted":
                raise DecisionError(f"同主题决策冲突: {path.name} / {other.name}")
    except (OSError, UnicodeError) as exc:
        raise DecisionError(f"无法核实 ADR: {library}/{identity}: {exc}") from exc
    if body["status"] != "Accepted":
        raise DecisionError(f"{library}/{identity} 尚未生效")
    column = None
    for line in context.splitlines():
        if not line.strip().startswith("|"):
            column = None
            continue
        cells = re.split(r"(?<!\\)\|", line.strip())[1:-1]
        values = [cell.strip() for cell in cells]
        if "决策编号" in values and "ADR锚点" in values:
            column = values.index("决策编号")
        elif column is not None and column < len(values):
            if values[column] == identity and any(f"]({path.name})" in cell for cell in values):
                return
    raise DecisionError(f"{library}/{identity} 未登记在 CONTEXT")


def validate_context_links(text: str, adrs: Iterable[ADR]) -> list[str]:
    """Every ADR referenced in CONTEXT must resolve to an existing ADR."""
    known = {adr.identity for adr in adrs}
    missing = [identifier for identifier in ADR_REF.findall(text) if identifier not in known]
    return sorted(set(missing))


def _locate_adr(directory: Path, identity: str) -> Path:
    if not ADR_ID.fullmatch(identity):
        raise DecisionError(f"非法或未决 ADR 引用: {identity}")
    number = int(identity[4:])
    matches = []
    for path in Path(directory).iterdir():
        matched = ADR_NAME.fullmatch(path.name)
        if matched and int(matched["num"]) == number:
            matches.append(path)
    if len(matches) != 1:
        raise DecisionError(f"无法唯一核实 ADR: {identity}")
    path = matches[0]
    if not stat.S_ISREG(path.lstat().st_mode):
        raise DecisionError(f"ADR 正文须为普通文件: {identity}")
    return path


def scan_adrs(directory: Path, *, library: str) -> list[dict[str, Any]]:
    """Read-only ADR listing. Does not rebuild CONTEXT."""
    if not str(library).strip():
        raise DecisionError("ADR 查询须指定归属库")
    directory = Path(directory)
    records = []
    try:
        names = sorted(item for item in directory.iterdir()
                       if item.name.startswith("ADR-") and item.suffix == ".md")
        if any(not stat.S_ISREG(item.lstat().st_mode) for item in names):
            raise DecisionError("无法完整读取 ADR 来源: 来源须为普通文件")
        for path in names:
            number, slug = parse_adr_filename(path.name)
            body = _adr_body(path.read_bytes().decode("utf-8"), path.name)
            records.append({
                "id": f"ADR-{number:03d}",
                "slug": slug,
                "status": body["status"],
                "decision": body["decision"],
                "scope": body["scope"],
                "library": library,
                "path": path.name,
            })
    except (OSError, UnicodeError) as exc:
        raise DecisionError(f"无法完整读取 ADR 来源: {exc}") from exc
    return records


def apply_transition(
    directory: Path, identity: str, target: str, *, library: str, approval: Approval | None = None,
) -> dict[str, Any]:
    """Apply an approved ADR status change to the body. Does not rebuild CONTEXT."""
    if not str(library).strip():
        raise DecisionError("ADR 审批须指定归属库")
    path = _locate_adr(Path(directory), identity)
    content = path.read_bytes()
    number, slug = parse_adr_filename(path.name)
    info = _adr_body(content.decode("utf-8"), path.name)
    adr = ADR(number, slug, info["decision"], info["status"], info["scope"], library=library)
    approve_transition(adr, target, content=content, approval=approval)
    text = content.decode("utf-8")
    updated = []
    replaced = False
    section = ""
    for raw in text.splitlines(keepends=True):
        stripped = raw.strip()
        heading = re.match(r"^#{1,6}\s+(.+?)\s*$", stripped)
        if heading:
            section = heading.group(1)
            updated.append(raw)
            continue
        if not replaced and section.startswith("状态") and stripped:
            prefix = raw[: len(raw) - len(raw.lstrip())]
            newline = "\n" if raw.endswith("\n") else ""
            marker = "- " if stripped.startswith(("-", "*")) else ""
            updated.append(f"{prefix}{marker}{target}{newline}")
            replaced = True
            continue
        updated.append(raw)
    if not replaced:
        raise DecisionError(f"{path.name}: 缺少合法状态或决策正文")
    path.write_bytes("".join(updated).encode("utf-8"))
    return {"id": identity, "status": target, "library": library, "writes": True}


__all__ = [
    "ADR",
    "Approval",
    "ContextPreview",
    "apply_context",
    "apply_transition",
    "approve_transition",
    "CONTEXT_COLUMNS",
    "DecisionError",
    "LIFECYCLE_STATES",
    "TRANSITIONS",
    "distinguish_library",
    "find_conflicts",
    "next_number",
    "parse_adr_filename",
    "plan_context",
    "preview_context",
    "require_accepted",
    "rebuild_context",
    "scan_adrs",
    "supersede_graph",
    "validate_context_links",
    "validate_supersede_chains",
    "transition_subject",
]
