"""Read-only ticket inspection."""
from dataclasses import dataclass, field
from pathlib import Path
import sys
import hashlib
import json
from graphlib import CycleError, TopologicalSorter
import re

import yaml

from .evidence_core.requirements import TicketLoader, verified_references
from . import business
from .workspace import resolve_issue

# scripts/sdd.py and direct API callers add only the skill root.
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
try:
    from modules.core.foundation.common.markdown import parse_markdown
finally:
    sys.path.pop(0)


@dataclass
class Ticket:
    header: dict
    requirements: str
    criteria: str
    evidence: str
    blocks: list
    prose: bytes
    snapshot: dict | None = None
    shared_text: dict = field(default_factory=dict)


SOURCE_HEADING = "### SDD 设计快照 v1"
SOURCE = "SDD-Snapshot-v1 "


def source_line(snapshot):
    fields = {"unit", "source", "version", "requirement", "design", "shared"}
    if not isinstance(snapshot, dict) or snapshot.keys() != fields:
        raise ValueError("设计快照字段不完整或未知")
    shared = snapshot["shared"]
    if not isinstance(shared, dict):
        raise ValueError("共享约束须为映射")
    values = [snapshot[k] for k in fields - {"shared"}] + list(shared) + list(shared.values())
    if any(not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError("设计快照内容不能为空")
    if not re.fullmatch(r"\S+", snapshot["unit"]):
        raise ValueError("交付单元编号不能含空白")
    if any(not re.fullmatch(r"\S+ \S+", key) for key in shared):
        raise ValueError("共享约束键须为编号和版本，以空格分隔")
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
    return SOURCE + hashlib.sha256(raw.encode()).hexdigest() + " " + raw


def read_source(outcome):
    lines = [line for line in outcome.split("\n") if line.startswith(SOURCE)]
    if not lines:
        if SOURCE_HEADING in outcome.split("\n"):
            raise ValueError("缺少设计快照")
        return None
    value = json.loads(lines[0].split(" ", 2)[-1])
    if lines != [source_line(value)]:
        raise ValueError("设计快照重复或来源摘要不匹配")
    return value


class Snapshot:
    """One request only. Single-ticket calls load just the dependency closure."""

    def __init__(self, feature):
        self.feature = feature
        self.paths = {}
        self.tickets = {}
        self.accepted = set()
        self.legacy_consumers = {}

    def resolve(self, issue):
        if issue in self.paths:
            return self.paths[issue]
        return resolve_issue(self.feature, issue)

    def get(self, path):
        if path not in self.tickets:
            self.tickets[path] = parse_ticket(path)
        return self.tickets[path]


_CONTAINER = re.compile(rb"(?: {0,3}(?:>[ \t]?|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+))*")


def outside_fences(content, parsed):
    # Archive applies its own conservative policy to indented list continuations.
    start = 0
    chunks = []
    for region in parsed["excluded"]:
        if region["kind"] == "fence":
            chunks.append(content[start:region["start_byte"]])
            # Preserve the container marker so indented prose after the fence
            # remains part of its list item during archive link checks.
            prefix = _CONTAINER.match(content, region["start_byte"])[0]
            chunks.append(prefix + b"\n")
            start = region["end_byte"]
    return b"".join(chunks) + content[start:]


def yaml_blocks(content, parsed, start=0, end=None):
    blocks = []
    for region in parsed["excluded"]:
        a, b = region["start_byte"], region["end_byte"]
        if region["kind"] != "fence" or a < start or (end is not None and b > end):
            continue
        block = content[a:b].decode().replace("\r\n", "\n").replace("\r", "\n")
        match = re.fullmatch(r"^`{3}yaml[ \t]*\n(.*?)^`{3}[ \t]*\n?", block, re.M | re.S)
        if match:
            blocks.append(match[1])
    return blocks


def require_format(record, source):
    version = record.get("format_version") if isinstance(record, dict) else None
    if type(version) is not int or version != 1:
        raise ValueError(f"{source} format_version 不兼容或缺失，仅支持整数 1，须授权迁移后复验")


def execution_records(feature):
    path = feature / "execution.yaml"
    if path.is_symlink():
        raise ValueError("执行记录不能是符号链接")
    if not path.exists():
        return {}
    try:
        records = yaml.load(path.read_bytes(), Loader=TicketLoader)
    except yaml.YAMLError as exc:
        raise ValueError("无法解析执行基线") from exc
    if not isinstance(records, dict) or not records:
        raise ValueError("执行记录缺失或格式错误，无法确认 format_version")
    for record in records.values():
        require_format(record, "执行记录")
    return records


def load_ticket(feature, path):
    return parse_ticket(resolve_issue(feature, path)).header


def parse_ticket(path):
    content = path.read_bytes()
    content.decode("utf-8")  # Reject invalid text even in excluded regions.
    match = re.match(rb"---(?:\r\n?|\n)(.*?)(?:\r\n?|\n)---(?:\r\n?|\n)", content, re.S)
    if not match:
        raise ValueError("缺少 YAML 前置区")
    header = match[1].decode()
    ticket = yaml.load(header, Loader=TicketLoader)
    if not isinstance(ticket, dict):
        raise ValueError("工单头须为映射")
    require_format(ticket, "工单")
    key = ticket.get("id")
    if not isinstance(key, str) or not key.strip() or "#" in key:
        raise ValueError("id 须为非空字符串")
    if ticket.get("type") not in ("task", "verification"):
        raise ValueError("无效 type")
    if ticket.get("status") not in ("pending", "claimed", "implemented", "blocked", "integrated", "resolved"):
        raise ValueError("无效 status")
    if ticket["status"] == "pending" and "claim" in ticket:
        raise ValueError("pending 不得携带认领")
    if ticket["status"] in ("claimed", "implemented", "integrated"):
        claim = ticket.get("claim")
        keys = ("run", "workspace", "worker", "base", "started_at", "signature", "requirements_digest")
        if (not isinstance(claim, dict)
                or not all(isinstance(claim.get(k), str) and claim[k].strip() for k in keys)
                or any(len(claim[k]) != 64 or set(claim[k]) - set("0123456789abcdef")
                       for k in ("signature", "requirements_digest"))
                or not isinstance(claim.get("single", False), bool)):
            raise ValueError("活动认领缺失或格式错误")
    if ticket["status"] == "blocked":
        for field in ("reason", "unblock_when"):
            if not isinstance(ticket.get(field), str) or not ticket[field].strip():
                raise ValueError(f"blocked 缺少 {field}")
    if "reopen_id" in ticket and not re.fullmatch("[a-f0-9]{32}", str(ticket["reopen_id"])):
        raise ValueError("无效重开标识")
    if "impact" in ticket:
        impact = ticket["impact"]
        if (not isinstance(impact, dict) or set(impact) != {"action", "reason", "requirements"}
                or not all(isinstance(value, str) for value in impact.values())
                or impact["action"] not in ("rework", "reverify", "unaffected")
                or not re.fullmatch("[a-f0-9]{64}", impact["requirements"])):
            raise ValueError("无效 impact，须记录处理方式、理由和需求摘要")
    deps = ticket.get("blocked_by")
    if not isinstance(deps, list) or not all(isinstance(d, str) and d.strip() for d in deps):
        raise ValueError("blocked_by 须为字符串列表")
    parsed = parse_markdown(content)
    if not any(h["level"] == 1 and h["heading"] for h in parsed["sections"]):
        raise ValueError("缺少标题")
    sections = {}
    for h in parsed["sections"]:
        if h["level"] != 2:
            continue
        name = h["heading"]
        if name in sections:
            raise ValueError(f"重复章节 {name}")
        start, stop = h["start_byte"], h["end_byte"]
        line = content[start:stop].splitlines(keepends=True)[0]
        sections[name] = (start, start + len(line.rstrip(b"\r\n")), stop)
    for name in ("Outcome", "Acceptance Criteria"):
        if name not in sections:
            raise ValueError(f"缺少 {name}")
        _, a, b = sections[name]
        if not content[a:b].strip():
            raise ValueError(f"缺少 {name}")
    _, left, right = sections["Outcome"]
    headings = [h for h in parsed["sections"]
                if h["level"] == 3 and left < h["start_byte"] < right]
    visible = bytearray(content[left:right])
    for region in parsed["excluded"]:
        start, end = region["start_byte"], region["end_byte"]
        if region["kind"] == "fence" and left <= start < right:
            visible[start - left:end - left] = re.sub(rb"[^\r\n]", b" ", content[start:end])
    outcome = visible.decode().replace("\r\n", "\n")
    markers = re.findall(r"(?m)^SDD-Snapshot-(\S*)", outcome)
    versions = [h["heading"] for h in headings
                if re.fullmatch(r"SDD 设计快照\s+v[0-9]+", h["heading"])]
    shared_text = {}
    if versions == [business.HEADING] and markers == ["v2"]:
        source, shared_text = business.read(content, left, right, headings, visible)
    elif versions in ([], [SOURCE_HEADING[4:]]) and markers in ([], ["v1"]):
        source = read_source(outcome)
    else:
        raise ValueError("设计快照重复、缺失或版本未知")
    if source is not None:
        for name in ("Verification", "Evidence"):
            if name not in sections:
                raise ValueError(f"缺少 {name}")
        _, left, right = sections["Verification"]
        if not content[left:right].strip():
            raise ValueError("缺少验证条件")
    _, a, b = sections["Acceptance Criteria"]
    criteria = content[a:b].decode().replace("\r\n", "\n")
    if re.search(r"[\r\v\f\x1c-\x1e\x85\u2028\u2029]", criteria):
        raise ValueError("验收条件须为单行复选框，仅支持 LF 或 CRLF 换行")
    for line in criteria.split("\n"):
        if line.strip() and (not re.fullmatch(r"- \[[ xX]\] +\S.*", line)
                             or re.search(r"\s- \[[ xX]\] +", line)):
            raise ValueError("验收条件每个非空行须为单行复选框，请按「- [ ] 条件」逐项填写")
    feature = path.parent.parent
    ticket["blocked_by"] = [ref.removeprefix(feature.name + "#") for ref in deps]
    start, first, stop = sections.get("Evidence", (len(content),) * 3)
    evidence = content[first:stop].decode().replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"(?m)^- \[[ xX]\](?= +\S)", "- []", criteria).encode()
    # Apply substitutions from the end so both offsets stay in original bytes.
    original = content
    for left, right, replacement in sorted([(start, stop, b""), (a, b, normalized)], reverse=True):
        content = content[:left] + replacement + content[right:]
    requirements = content[match.end():].decode().replace("\r\n", "\n").replace("\r", "\n")
    prose = outside_fences(original, parsed)
    return Ticket(ticket, requirements.strip(), criteria,
                  evidence, yaml_blocks(original, parsed, first, stop), prose, source, shared_text)


def inspect_feature(feature, *, snapshot=None, pending_revision=None):
    if snapshot is None:
        snapshot = Snapshot(feature)
    tickets, paths, errors = {}, {}, []
    try:
        execution_records(feature)
    except (ValueError, OSError) as exc:
        errors.append({"code": "invalid", "path": "execution.yaml", "message": str(exc)})
    directory = feature / "issues"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError("无效 issues 目录")
    files = sorted(p for p in directory.iterdir() if p.suffix == ".md") if directory.exists() else []
    for path in files:
        try:
            resolved = snapshot.resolve(path)
            ticket = snapshot.get(resolved).header
        except (ValueError, yaml.YAMLError, OSError) as exc:
            errors.append({"code": "invalid", "path": path.name, "message": str(exc)})
            continue
        key = ticket["id"]
        if key in tickets:
            errors.append({"code": "duplicate", "id": key, "paths": [paths[key], path.name]})
            continue
        snapshot.paths[key] = resolved
        tickets[key], paths[key] = ticket, path.name

    try:
        snapshot.legacy_consumers = business.check_shared(
            feature, snapshot.tickets.values(), pending=pending_revision)
    except (ValueError, OSError) as exc:
        errors.append({"code": "invalid", "message": str(exc)})
    for key, filename in paths.items():
        if filename[:-3].split("-", 1)[0] != key:
            errors.append({"code": "id_mismatch", "path": filename, "id": key})
    graph = {key: item["blocked_by"] for key, item in tickets.items()}
    for key, deps in graph.items():
        for ref in deps:
            if ref not in tickets:
                errors.append({"code": "missing", "path": paths[key], "ref": ref})
    try:
        order = list(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        errors.append({"code": "cycle", "cycle": exc.args[1]})

    statuses = {key: item["status"] for key, item in tickets.items()}
    blocked = {key: {"reason": item["reason"], "unblock_when": item["unblock_when"]}
               for key, item in tickets.items() if statuses[key] == "blocked"}
    ready, waiting, unmet_by_issue = [], {}, {}
    heads = {}
    if not errors:
        prerequisites = {ref for deps in graph.values() for ref in deps}
        accepted = snapshot.accepted
        for key in order:
            if (key in prerequisites and statuses[key] == "resolved"
                    and accepted.issuperset(graph[key])
                    and verified_references(snapshot, key) is not None):
                accepted.add(key)
        usable = set(accepted)
        for key in order:
            if statuses[key] == "integrated" and usable.issuperset(graph[key]):
                from .integration import available
                if head := available(snapshot, key):
                    heads[key] = head
                    usable.add(key)
        for key, deps in graph.items():
            unmet = [ref for ref in deps if ref not in usable]
            if unmet:
                unmet_by_issue[key] = unmet
            if statuses[key] != "pending":
                continue
            if unmet:
                waiting[key] = unmet
            else:
                ready.append(key)
    extra = {"integrated_heads": heads} if "integrated" in statuses.values() else {}
    return {**extra, "ok": not errors, "errors": errors, "ready": ready, "waiting": waiting,
            "unmet_dependencies": unmet_by_issue, "blocked": blocked, "statuses": statuses, "dependencies": graph}
