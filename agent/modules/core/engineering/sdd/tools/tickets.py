"""Read-only ticket inspection."""
from graphlib import CycleError, TopologicalSorter
import re

import yaml

from .workspace import resolve_issue


class TicketLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep)
        if len(mapping) != len(node.value):
            raise ValueError("YAML 字段重复")
        return mapping


def load_ticket(feature, path):
    text = resolve_issue(feature, path).read_text(encoding="utf-8")
    header, end, body = text[4:].partition("\n---\n")
    if not text.startswith("---\n") or not end:
        raise ValueError("缺少 YAML 前置区")
    ticket = yaml.load(header, Loader=TicketLoader)
    if not isinstance(ticket, dict):
        raise ValueError("工单头须为映射")
    key = ticket.get("id")
    if not isinstance(key, str) or not key.strip() or "#" in key:
        raise ValueError("id 须为非空字符串")
    if ticket.get("type") not in ("task", "verification"):
        raise ValueError("无效 type")
    if ticket.get("status") not in ("pending", "claimed", "implemented", "blocked", "resolved"):
        raise ValueError("无效 status")
    if ticket["status"] == "blocked":
        for field in ("reason", "unblock_when"):
            if not isinstance(ticket.get(field), str) or not ticket[field].strip():
                raise ValueError(f"blocked 缺少 {field}")
    deps = ticket.get("blocked_by")
    if not isinstance(deps, list) or not all(isinstance(d, str) and d.strip() for d in deps):
        raise ValueError("blocked_by 须为字符串列表")
    if not re.search(r"^#[ \t]+\S", body, re.M):
        raise ValueError("缺少标题")
    parts = re.split(r"^##[ \t]+(.+?)\s*$", body, flags=re.M)
    sections = dict(zip(parts[1::2], parts[2::2]))
    for name in ("Outcome", "Acceptance Criteria"):
        if not sections.get(name, "").strip():
            raise ValueError(f"缺少 {name}")
    ticket["blocked_by"] = [ref.removeprefix(feature.name + "#") for ref in ticket["blocked_by"]]
    return ticket


def inspect_feature(feature):
    tickets, paths, errors = {}, {}, []
    directory = feature / "issues"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError("无效 issues 目录")
    files = sorted(p for p in directory.iterdir() if p.suffix == ".md") if directory.exists() else []
    for path in files:
        try:
            ticket = load_ticket(feature, path)
        except (ValueError, yaml.YAMLError, OSError) as exc:
            errors.append({"code": "invalid", "path": path.name, "message": str(exc)})
            continue
        key = ticket["id"]
        if key in tickets:
            errors.append({"code": "duplicate", "id": key, "paths": [paths[key], path.name]})
            continue
        tickets[key], paths[key] = ticket, path.name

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
    ready, waiting = [], {}
    if not errors:
        from .acceptance import prerequisite_accepted

        prerequisites = {ref for deps in graph.values() for ref in deps}
        accepted = set()
        for key in order:
            if (key in prerequisites and statuses[key] == "resolved"
                    and accepted.issuperset(graph[key]) and prerequisite_accepted(feature, key)):
                accepted.add(key)
        for key, deps in graph.items():
            if statuses[key] != "pending":
                continue
            unmet = [ref for ref in deps if ref not in accepted]
            if unmet:
                waiting[key] = unmet
            else:
                ready.append(key)
    return {"ok": not errors, "errors": errors, "ready": ready, "waiting": waiting,
            "blocked": blocked, "statuses": statuses, "dependencies": graph}
