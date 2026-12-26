"""Read-only SDD acceptance decisions."""
import hashlib
import json
import os
import re

import yaml

from .tickets import TicketLoader, inspect_feature, load_ticket
from .workspace import export_materials, resolve_issue


def _parts(path):
    body = path.read_text(encoding="utf-8").partition("\n---\n")[2]
    parts = re.split(r"^##[ \t]+Evidence[ \t]*$", body, flags=re.M)
    if len(parts) > 2:
        raise ValueError("重复 Evidence")
    if len(parts) == 1:
        return body, ""
    evidence, *rest = re.split(r"(?m)(?=^##[ \t])", parts[1], maxsplit=1)
    return parts[0] + "".join(rest), evidence


def _criteria_parts(body):
    parts = re.split(r"(^##[ \t]+Acceptance Criteria[ \t]*$)", body, flags=re.M)
    if len(parts) != 3:
        raise ValueError("验收条件章节不唯一")
    before, heading, tail = parts
    criteria, *rest = re.split(r"(?=^##[ \t])", tail, maxsplit=1, flags=re.M)
    return before + heading, criteria, "".join(rest)


def requirements_digest(feature, issue=None):
    return _requirements(feature, issue)[0]


def _requirements(feature, issue):
    paths = ([resolve_issue(feature, issue)] if issue is not None
             else sorted((feature / "issues").glob("*.md")))
    data = {}
    for name in ("spec.md", "plan.md"):
        if (feature / name).exists():
            data[name] = export_materials(feature, [name])[name].decode()
    root = paths[0] if issue is not None else None
    reopened = set()
    seen = set()
    while paths:
        path = paths.pop()
        if path in seen:
            continue
        seen.add(path)
        ticket = load_ticket(feature, path)
        body, evidence = _parts(path)
        before, criteria, after = _criteria_parts(body)
        criteria = re.sub(r"(?m)^- \[[ xX]\](?= +\S)", "- []", criteria)
        data[path.name] = [ticket["type"], ticket["blocked_by"],
                           (before + criteria + after).strip()]
        if "reopen_id" in ticket:
            data[path.name].append(ticket["reopen_id"])
            if path != root:
                reopened.add(ticket["id"])
        if issue is None:
            data[path.name].append(evidence)
            if "impact" in ticket:
                data[path.name].append(ticket["impact"])
        else:
            paths.extend(resolve_issue(feature, dep) for dep in ticket["blocked_by"])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(), reopened


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _failures(record):
    baseline, failures, exceptions = (record.get(k) for k in ("baseline", "failures", "exceptions"))
    for cases in (baseline, failures):
        if not isinstance(cases, dict) or any(
                not _text(key) or impact not in ("inside", "outside", "unknown")
                for key, impact in cases.items()):
            raise ValueError("失败记录须按用例标明影响")
    if not isinstance(exceptions, dict) or exceptions.keys() - failures.keys():
        raise ValueError("例外未对应实际失败")
    for case, impact in failures.items():
        if case in exceptions:
            waiver = exceptions[case]
            if (isinstance(waiver, dict) and _text(waiver.get("scope"))
                    and _text(waiver.get("authorization"))):
                continue
        elif impact == "outside" and baseline.get(case) == impact:
            continue
        raise ValueError(f"未解除失败 {case} ({impact})")


def _validate(feature, body, digest, count, context, final):
    blocks = re.findall(r"^```yaml[ \t]*\n(.*?)^```[ \t]*$", body, re.M | re.S)
    if len(blocks) != 1:
        raise ValueError("需要唯一 YAML 验收记录")
    record = yaml.load(blocks[0], Loader=TicketLoader)
    if not isinstance(record, dict) or record.get("requirements") != digest:
        raise ValueError("有效要求不匹配")
    for field in ("version", "dirty", "environment", "commands", "inputs", "limitations"):
        if not _text(record.get(field)):
            raise ValueError(f"缺少 {field}")
    if record.get("verdict") != "pass":
        raise ValueError("验收未通过")
    references = record.get("references", {})
    if not isinstance(references, dict):
        raise ValueError("references 须为路径到 SHA-256 的映射")
    for name, expected in references.items():
        if not _text(name) or not name.startswith("evidence/"):
            raise ValueError("外置证据必须位于 evidence/")
        content, = export_materials(feature, [name]).values()
        if not content.strip() or hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"外置证据为空或已改变 {name}")
    _failures(record)
    results = record.get("results")
    if not isinstance(results, list) or len(results) != count or not all(map(_text, results)):
        raise ValueError("缺少逐项实际结果")
    if context is not None:
        for field in ("version", "dirty", "environment", "commands"):
            if not isinstance(context, dict) or context.get(field) != record[field]:
                raise ValueError(f"验证上下文不匹配 {field}")
    if final and not _text(record.get("scope")):
        raise ValueError("缺少最终范围")
    for axis in ("standards", "behavior"):
        if (final or axis in record) and record.get(axis) != "pass":
            raise ValueError(f"审查未通过 {axis}")


def _ticket(feature, issue, context, final):
    body, evidence = _parts(resolve_issue(feature, issue))
    _, criteria, _ = _criteria_parts(body)
    lines = criteria.strip().splitlines()
    if not lines or any(not re.fullmatch(r"- \[[xX]\] +\S.*", line)
                        for line in lines if line.strip()):
        raise ValueError("验收条件未逐项勾选")
    digest, reopened = _requirements(feature, issue)
    if reopened:
        ticket = load_ticket(feature, issue)
        claim = ticket.get("claim") or {}
        impact = ticket.get("impact") or {}
        fresh = isinstance(claim, dict) and claim.get("requirements_digest") == digest
        if not fresh and not (
                isinstance(impact, dict) and impact.get("requirements") == digest
                and impact.get("action") in ("reverify", "unaffected")
                and _text(impact.get("reason"))):
            raise ValueError(f"须评估上游重开影响 {sorted(reopened)}")
    _validate(feature, evidence, digest,
              sum(bool(line.strip()) for line in lines), context, final)


def prerequisite_accepted(feature, issue):
    """Check historical evidence independently of the current worker's context."""
    try:
        _ticket(feature, issue, None, False)
    except (ValueError, OSError, RuntimeError, yaml.YAMLError):
        return False
    return True


def acceptance_errors(feature, issue=None, *, context=None):
    """Return blocking diagnostics for a proposed resolution or final delivery."""
    try:
        if context is None:
            context = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"))
        if not isinstance(context, dict):
            raise ValueError("缺少当前上下文")
        if issue is not None:
            _ticket(feature, issue, context, False)
        else:
            graph = inspect_feature(feature)
            if not graph["ok"] or set(graph["statuses"].values()) != {"resolved"}:
                raise ValueError("工单未全部完成")
            statuses = graph["statuses"]
            report = "evidence/acceptance.md"
            if len(statuses) == 1 and not (feature / report).exists():
                _ticket(feature, next(iter(statuses)), context, True)
            else:
                for key in statuses:
                    _ticket(feature, key, None, False)
                body = export_materials(feature, [report])[report].decode()
                _validate(feature, body, requirements_digest(feature), len(statuses), context, True)
        return []
    except (ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        return [str(exc)]


def feature_status(feature, graph):
    statuses = set(graph["statuses"].values())
    errors = []
    if not graph["ok"]:
        state = "blocked"
    elif not statuses:
        state = "draft"
    elif statuses == {"pending"}:
        state = "ready"
    elif statuses == {"resolved"}:
        errors = acceptance_errors(feature)
        state = "verifying" if errors else "completed"
    elif graph["ready"] or statuses & {"claimed", "implemented"}:
        state = "implementing"
    else:
        state = "blocked"
    return dict(graph, state=state, acceptance_errors=errors)
