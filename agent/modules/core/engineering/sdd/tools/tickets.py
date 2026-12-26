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
    raw = resolve_issue(feature, path).read_bytes().decode("utf-8").replace("\r\n", "\n")
    text = raw.replace("\r", "\n")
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
    if not re.search(r"^#[ \t]+\S", body, re.M):
        raise ValueError("缺少标题")
    # 按通用换行定位章节，保留原文中的孤立 CR 供验收条件校验。
    raw_body = raw[len(text) - len(body):]
    headings = list(re.finditer(r"^##[ \t]+(.+?)\s*$", body, re.M))
    sections = {}
    for index, heading in enumerate(headings):
        stop = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        sections[heading[1]] = raw_body[heading.end():stop]
    for name in ("Outcome", "Acceptance Criteria"):
        if not sections.get(name, "").strip():
            raise ValueError(f"缺少 {name}")
    if sum(h[1] == "Acceptance Criteria" for h in headings) != 1:
        raise ValueError("验收条件章节不唯一")
    criteria = sections["Acceptance Criteria"]
    if re.search(r"[\r\v\f\x1c-\x1e\x85\u2028\u2029]", criteria):
        raise ValueError("验收条件须为单行复选框，仅支持 LF 或 CRLF 换行")
    for line in criteria.split("\n"):
        if line.strip() and not re.fullmatch(r"- \[[ xX]\] +\S.*", line):
            raise ValueError("验收条件每个非空行须为单行复选框，请按「- [ ] 条件」逐项填写")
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
    ready, waiting, unmet_by_issue = [], {}, {}
    if not errors:
        from .acceptance import prerequisite_accepted

        prerequisites = {ref for deps in graph.values() for ref in deps}
        accepted = set()
        for key in order:
            if (key in prerequisites and statuses[key] == "resolved"
                    and accepted.issuperset(graph[key]) and prerequisite_accepted(feature, key)):
                accepted.add(key)
        for key, deps in graph.items():
            unmet = [ref for ref in deps if ref not in accepted]
            if unmet:
                unmet_by_issue[key] = unmet
            if statuses[key] != "pending":
                continue
            if unmet:
                waiting[key] = unmet
            else:
                ready.append(key)
    return {"ok": not errors, "errors": errors, "ready": ready, "waiting": waiting,
            "unmet_dependencies": unmet_by_issue, "blocked": blocked, "statuses": statuses, "dependencies": graph}
