"""同一 Feature 内的增量修订。占用和状态迁移沿用 ownership。"""
from graphlib import TopologicalSorter

from .tickets import inspect_feature


def plan(feature, roots, decisions=None):
    """先列暂停范围，再按人工核实的结论分流已有结果。"""
    return _plan(inspect_feature(feature), roots, decisions)


def _plan(graph, roots, decisions=None):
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
    review = [k for k in pause if states[k] in ("implemented", "integrated", "resolved")]
    result = dict(pause=pause, release=active, review=review,
                  refresh=[k for k in pause if states[k] == "pending"],
                  notify=[k for k in pause if states[k] == "claimed"],
                  reconcile=[k for k in pause if states[k] == "implemented"])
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
    return dict(result, reopen=[k for k in groups["rework"] if states[k] in ("integrated", "resolved")],
                **groups)


def _verified_decision(entry):
    if not isinstance(entry, list) or len(entry) != 3:
        return False
    action, reason, proof = entry
    if action == "unaffected":
        if not isinstance(proof, dict) or proof.get("status") != "verified":
            return False
        proof = proof.get("evidence")
    return (action in ("rework", "reverify", "unaffected")
            and all(isinstance(v, str) and v.strip() for v in (reason, proof)))


def preview(feature, change):
    """Filter approved section digests, then expand through actual prerequisites."""
    from .tickets import Snapshot

    view = Snapshot(feature)
    graph = inspect_feature(feature, snapshot=view, pending_revision=change)
    if not graph["ok"]:
        raise ValueError(graph["errors"])
    before, after = change["before"], change["after"]
    missing = {ref for sections in (before, after) for ref, digest in sections.items()
               if not isinstance(digest, str) or not digest.strip()}
    changed = missing | {ref for ref in before.keys() | after.keys()
                         if before.get(ref) != after.get(ref)}
    candidates, unresolved, behaviors = {}, set(), {}
    shared = change["shared"]
    for pair in shared.values():
        if (not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
                or not all(isinstance(v, str) and v.strip() for v in pair)):
            raise ValueError("共享约束须列出不同的前后版本")
    for key, path in view.paths.items():
        source = view.get(path).snapshot
        if not source or "behaviors" not in source or source["source"] != change["source"]:
            continue
        refs = set().union(*source["behaviors"].values())
        consumed = source["shared"].keys() & shared.keys()
        hits = (refs & changed) | consumed
        if refs & missing or any(source["shared"][k] != shared[k][0] for k in consumed):
            unresolved.add(key)
        if hits:
            candidates[key] = sorted(hits)
            behaviors[key] = sorted(source["behaviors"])
    result = _plan(graph, candidates) if candidates else dict(pause=[], release=[], review=[])
    decisions = change.get("decisions", {})
    groups = dict(rework=[], reverify=[], unaffected=[], unknown=[])
    for key in result["pause"]:
        entry = decisions.get(key)
        if (key in unresolved or not _verified_decision(entry)
                or set(graph["dependencies"][key]).intersection(groups["unknown"])):
            groups["unknown"].append(key)
        else:
            groups[entry[0]].append(key)
    return dict(result, candidates=candidates, behaviors=behaviors, decisions=decisions, **groups)


def _check_revision(feature, drafts, revision):
    import json

    from .tickets import outside_fences, parse_markdown

    content = (feature / "design.md").read_bytes()
    lines = outside_fences(content, parse_markdown(content)).decode().splitlines()
    records = [line.removeprefix("SDD-Revision ") for line in lines
               if line.startswith("SDD-Revision ")]
    if (not records or json.loads(records[-1]) != revision
            or not all(isinstance(revision.get(k), str) and revision[k].strip()
                       for k in ("authorization", "reviewer", "diff"))):
        raise ValueError("缺少原设计修订、授权或兼容判断依据")
    report = preview(feature, revision)
    required = set(report["rework"]) & report["candidates"].keys()
    if (report["unknown"] or report["release"] or drafts.keys() != required
            or revision["decisions"].keys() != set(report["pause"])):
        raise ValueError("影响未明、未交接或修订范围不符")


def _check_shared(tickets, source, known):
    from .tickets import parse_markdown

    for ticket in tickets:
        meta = ticket.snapshot
        if (not meta or "behaviors" not in meta or meta["source"] != source
                or not meta["shared"]):
            continue
        sections = parse_markdown(ticket.prose)["sections"]
        section = next(h for h in sections if h["level"] == 3 and h["heading"] == "共享约束")
        lines = ticket.prose[section["start_byte"]:section["end_byte"]].decode().splitlines()
        for key, version in meta["shared"].items():
            texts = [line.split(maxsplit=2)[2] for line in lines
                     if line.split()[:2] == [key, version] and len(line.split()) >= 3]
            if len(texts) != 1 or known.setdefault((key, version), texts[0]) != texts[0]:
                raise ValueError(f"共享约束同版本正文冲突 {key} {version}")


def _check_business(old, new, revision):
    if not revision or not new or "behaviors" not in new:
        raise ValueError("业务票须绑定设计修订并保留业务快照")
    if (old["source"] != new["source"] or new["source"] != revision["source"]
            or old["behaviors"].keys() != new["behaviors"].keys()
            or [old["version"], new["version"]] != revision["versions"]):
        raise ValueError("业务来源、行为或版本不符")
    expected = old["shared"].copy()
    for key, (previous, current) in revision["shared"].items():
        if key in expected:
            if expected[key] != previous or previous == current:
                raise ValueError("共享修订版本不符")
            expected[key] = current
    if new["shared"] != expected:
        raise ValueError("共享约束未同步")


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


def _prepare(feature, drafts, revision):
    import re
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .business import check_shared
    from .publish import verify_batch
    from .tickets import Snapshot, parse_ticket

    if revision is not None:
        _check_revision(feature, drafts, revision)
    view = Snapshot(feature)
    graph = inspect_feature(feature, snapshot=view, pending_revision=revision)
    if _plan(graph, drafts)["release"]:
        raise ValueError("先按原权解除影响链的活动认领")
    known = {}
    if revision:
        _check_shared(view.tickets.values(), revision["source"], known)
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
            if old.snapshot and "behaviors" in old.snapshot:
                _check_business(old.snapshot, updated.snapshot, revision)
            elif old.snapshot and (not updated.snapshot or "unit" not in updated.snapshot or
                                 old.snapshot["unit"] != updated.snapshot["unit"]):
                raise ValueError("修订须保留设计单元")
            result[path] = data
            view.tickets[path] = updated
        if revision:
            _check_shared(view.tickets.values(), revision["source"], known)
            check_shared(feature, view.tickets.values())
        verify_batch(view, [])
    return result


def revise(feature, drafts, expected, token, *, revision=None):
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

            for path, data in _prepare(feature, drafts, revision).items():
                current[path] = publish(path, current[path], data, guard)
                guard()
    return current
