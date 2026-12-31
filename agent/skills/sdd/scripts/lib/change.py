"""同一 Feature 内的增量修订。占用和状态迁移沿用 ownership。"""
from graphlib import TopologicalSorter

from .tickets import inspect_feature


def plan(feature, roots, decisions=None):
    """先列暂停范围，再按人工核实的结论分流已有结果。"""
    graph = inspect_feature(feature)
    if not graph["ok"]:
        raise ValueError(graph["errors"])
    deps = graph["dependencies"]
    affected = set(roots)
    if not affected or not affected <= deps.keys():
        raise ValueError("缺少变更票或票号越界")
    pause = []
    for key in TopologicalSorter(deps).static_order():
        if key in affected or affected.intersection(deps[key]):
            affected.add(key)
            pause.append(key)
    states = graph["statuses"]
    active = [k for k in pause if states[k] in ("claimed", "implemented")]
    review = [k for k in pause if states[k] in ("implemented", "resolved")]
    result = dict(pause=pause, release=active, review=review)
    if decisions is None:
        return result
    if decisions.keys() != set(review):
        raise ValueError("须逐票评估已有结果")
    groups = {"rework": [], "reverify": [], "unaffected": []}
    for key in review:
        action, reason = decisions[key]
        if action not in groups or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{key} 缺少影响判断或理由")
        groups[action].append(key)
    return dict(result, reopen=[k for k in groups["rework"] if states[k] == "resolved"],
                **groups)


def versions(feature):
    from .ownership import graph_snapshot
    from .workspace import snapshot

    current = graph_snapshot(feature)
    for name in ("spec.md", "design.md", "plan.md", ".sdd-owner"):
        current[feature / name] = snapshot(feature / name)
    return current


def _decision_lines(content):
    from .tickets import parse_markdown

    for section in parse_markdown(content)["sections"]:
        if section["level"] == 2 and section["heading"] == "Decisions":
            body = content[section["start_byte"]:section["end_byte"]]
            return body.rstrip(b"\r\n").splitlines()
    return []


def _prepare(feature, drafts):
    import re
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .publish import verify_batch
    from .tickets import Snapshot, parse_ticket

    if plan(feature, drafts)["release"]:
        raise ValueError("先按原权解除影响链的活动认领")
    view = Snapshot(feature)
    graph = inspect_feature(feature, snapshot=view)
    if not graph["ok"]:
        raise ValueError(graph["errors"])
    result = {}
    front = re.compile(rb"---\r?\n.*?\r?\n---\r?\n", re.S)
    with TemporaryDirectory() as root:
        issues = Path(root) / feature.name / "issues"
        issues.mkdir(parents=True)
        for key, draft in drafts.items():
            path = view.resolve(key)
            old = view.get(path)
            if old.header["status"] != "pending":
                raise ValueError(f"{key} 须先退回 pending")
            staged = issues / path.name
            staged.write_bytes(draft)
            proposed = parse_ticket(staged)
            for field in ("id", "type", "blocked_by"):
                if proposed.header[field] != old.header[field]:
                    raise ValueError(f"修订不能更换 {field}")
            # Only the body is editable. Preserve release reasons and reopen_id verbatim.
            original = path.read_bytes()
            header = front.match(original)
            replacement = front.match(draft)
            if not header or not replacement:
                raise ValueError("工单头换行不一致")
            data = header.group() + draft[replacement.end():]
            staged.write_bytes(data)
            updated = parse_ticket(staged)
            history = _decision_lines(original)
            if history and _decision_lines(data)[:len(history)] != history:
                raise ValueError("修订须保留 Decisions 原文，仅可追加")
            if updated.evidence != old.evidence:
                raise ValueError("修订须保留 Evidence")
            if old.snapshot and (not updated.snapshot or
                                 old.snapshot["unit"] != updated.snapshot["unit"]):
                raise ValueError("修订须保留设计单元")
            result[path] = data
            view.tickets[path] = updated
        verify_batch(view, [])
    return result


def revise(feature, drafts, expected, token):
    """按批准版本逐票替换正文。中断后保留现场，重新核对再继续。"""
    import secrets
    from contextlib import nullcontext
    from pathlib import Path

    from .ownership import locked, publish
    from .recovery.baseline import instance
    from .tickets import execution_records
    from .recovery.transfer import require_idle
    from .workspace import digest, read_record, snapshot, verify

    current = expected.copy()
    lease = feature / ".sdd-owner"
    with locked(feature):
        require_idle(feature)
        if versions(feature) != current:
            raise ValueError("修订版本变化")
        owner = read_record(lease, current[lease])
        if (not owner or owner.get("mode") != "dispatch" or owner["feature"] != str(feature)
                or not token or not secrets.compare_digest(owner["proof"], digest(token.encode()))
                or instance(owner) in execution_records(feature)):
            raise ValueError("须核实当前编排权")
        workspace = Path(owner["workspace"])
        writer = workspace / ".sdd-writer"
        with locked(workspace) if workspace != feature else nullcontext():
            stamp = snapshot(writer)
            if read_record(writer, stamp) != owner:
                raise ValueError("工作区归属冲突")

            def guard():
                verify(writer, stamp)
                if versions(feature) != current:
                    raise ValueError("修订期间有外部修改")

            for path, data in _prepare(feature, drafts).items():
                current[path] = publish(path, current[path], data, guard)
                guard()
    return current
