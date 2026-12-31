"""Verify one ticket against a caller-owned snapshot without rebuilding its graph."""
import hashlib
import json
import re

import yaml

from ..workspace import export_materials


class TicketLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep)
        if len(mapping) != len(node.value):
            raise ValueError("YAML 字段重复")
        return mapping


def _requirements(snapshot, issue, *, include_evidence=True):
    if issue is not None:
        paths = [snapshot.resolve(issue)]
    elif snapshot.paths:
        paths = list(snapshot.paths.values())
    else:
        paths = [snapshot.resolve(path) for path in (snapshot.feature / "issues").glob("*.md")]
    data = {}
    root = paths[0] if issue is not None else None
    reopened = set()
    seen = set()
    while paths:
        path = paths.pop()
        if path in seen:
            continue
        seen.add(path)
        parsed = snapshot.get(path)
        ticket = parsed.header
        data[path.name] = [ticket["type"], ticket["blocked_by"], parsed.requirements]
        if "reopen_id" in ticket:
            data[path.name].append(ticket["reopen_id"])
            if path != root:
                reopened.add(ticket["id"])
        if issue is None and include_evidence:
            data[path.name].append(parsed.evidence)
            if "impact" in ticket:
                data[path.name].append(ticket["impact"])
        elif issue is not None:
            paths.extend(snapshot.resolve(dep) for dep in ticket["blocked_by"])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(), reopened


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _failures(record):
    baseline, failures, exceptions = (record.get(k, {}) for k in ("baseline", "failures", "exceptions"))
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


def evidence_bytes(feature, name):
    if feature.parent.name != "archive":
        content, = export_materials(feature, [name]).values()
        return content
    path = feature / name
    if (".." in path.parts or not path.is_relative_to(feature / "evidence")
            or path.resolve() != path or not path.is_file()):
        raise ValueError("归档证据路径无效")
    return path.read_bytes()


def check_references(feature, record):
    references = record.get("references", {})
    if not isinstance(references, dict):
        raise ValueError("references 须为路径到 SHA-256 的映射")
    for name, expected in references.items():
        if not _text(name) or not name.startswith("evidence/"):
            raise ValueError("外置证据必须位于 evidence/")
        content = evidence_bytes(feature, name)
        if not content.strip() or hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"外置证据为空或已改变 {name}")
    return references


def evidence_record(blocks):
    if len(blocks) != 1:
        raise ValueError("需要唯一 YAML 验收记录")
    record = yaml.load(blocks[0], Loader=TicketLoader)
    if not isinstance(record, dict):
        raise ValueError("验收记录应为映射")
    if "format_version" in record:
        version = record["format_version"]
        if type(version) is not int or version != 1:
            raise ValueError("验收 format_version 不兼容，须逐票授权迁移")
    return record


def _coverage(results, ids, legacy):
    if legacy and isinstance(results, list) and all(map(_text, results)):
        # Old reports identify each ticket by a leading id, never by position alone.
        keys = [parts[0] for line in results if len(parts := line.split(maxsplit=1)) == 2]
        if len(results) == len(keys) == len(ids) and set(keys) == set(ids):
            return
    if (legacy or not isinstance(results, dict) or results.keys() != set(ids)
            or not all(map(_text, results.values()))):
        raise ValueError("统一结果须逐票覆盖全图，覆盖不明须逐票授权迁移")


def _policy(record, context):
    if context.get("gaps") or context.get("high_risk_findings"):
        raise ValueError("关键缺口或高风险发现未闭合")
    if context.get("changed") or record.get("changed"):
        if not _text(context.get("impact")) or context["impact"] != record.get("impact_analysis"):
            raise ValueError("须核实正式影响分析")
    if context.get("reuse") or record.get("reuse"):
        if (context.get("reuse_allowed") is not True or not _text(context.get("inputs"))
                or not _text(context.get("scope")) or not context.get("results")):
            raise ValueError("缺少复用许可或等效证据")
    risks = ("high_risk", "complex_parallel", "cross_module", "cross_system")
    independent = any(context.get(k) or record.get(k) for k in risks)
    verifier = context.get("verifier")
    main = context.get("main")
    if independent or main is not None or "verifier" in record or verifier is not None:
        if not _text(verifier) or verifier != record.get("verifier"):
            raise ValueError("验收者不匹配")
        if independent:
            workers = context.get("implementers")
            if (not _text(main) or not isinstance(workers, list) or not workers
                    or not all(map(_text, workers)) or verifier in [main, *workers]):
                raise ValueError("须由独立 Agent 验收")
        elif verifier != context.get("main", "main"):
            raise ValueError("须由主 Agent 验收")


def check_round(record, context):
    if not (context.get("same_round") or record.get("same_round")):
        return
    for field in ("round_id", "inputs", "version", "dirty", "environment"):
        if not _text(context.get(field)) or context[field] != record.get(field):
            raise ValueError(f"同轮同输入要求不满足 {field}")


def _validate(feature, record, digest, count, context, final, *, ids=None):
    legacy = "format_version" not in record
    if record.get("requirements") != digest:
        raise ValueError("有效要求不匹配")
    for field in ("version", "dirty", "environment", "commands"):
        if not _text(record.get(field)):
            raise ValueError(f"缺少 {field}")
    for field in ("inputs", "limitations", "scope"):
        required = legacy and (field != "scope" or final)
        if (required or field in record) and not _text(record.get(field)):
            raise ValueError(f"缺少 {field}")
    if legacy and not {"failures", "baseline", "exceptions"} <= record.keys():
        raise ValueError("旧记录缺少失败或例外信息")
    if record.get("verdict") != "pass" or record.get("verified", True) is not True:
        raise ValueError("验收未通过")
    if record.get("gaps") or record.get("high_risk_findings"):
        raise ValueError("关键缺口或高风险发现未闭合")
    references = check_references(feature, record)
    _failures(record)
    results = record.get("results")
    if ids is not None:
        _coverage(results, ids, legacy)
    elif not isinstance(results, list) or len(results) != count or not all(map(_text, results)):
        raise ValueError("缺少逐项实际结果")
    cases = record.get("counterexamples", {})
    if not isinstance(cases, dict) or any(not _text(k) or not _text(v) for k, v in cases.items()):
        raise ValueError("反例须按用例记录实测结果")
    if context is not None:
        _policy(record, context)
        check_round(record, context)
        for field in ("version", "dirty", "environment", "commands"):
            if not isinstance(context, dict) or context.get(field) != record[field]:
                raise ValueError(f"验证上下文不匹配 {field}")
        for field in ("limitations", "counterexamples", "failures", "references", "inputs", "scope", "results", "round_id"):
            if field in context and context[field] != record.get(field):
                raise ValueError(f"现场证据不匹配 {field}")
    for axis in ("standards", "behavior"):
        if (final or axis in record) and record.get(axis) != "pass":
            raise ValueError(f"审查未通过 {axis}")
    return references


def _ticket(snapshot, issue, context, final):
    parsed = snapshot.get(snapshot.resolve(issue))
    lines = parsed.criteria.strip().splitlines()
    if not lines or any(not re.fullmatch(r"- \[[xX]\] +\S.*", line)
                        for line in lines if line.strip()):
        raise ValueError("验收条件未逐项勾选")
    digest, reopened = _requirements(snapshot, issue)
    record = evidence_record(parsed.blocks)
    if reopened or "impact" in record or "impact" in parsed.header:
        ticket = parsed.header
        claim = ticket.get("claim") or {}
        inline = record.get("impact")
        if "impact" in record and not isinstance(inline, dict):
            raise ValueError("无效票内 impact")
        if inline is not None and "impact" in ticket and inline != ticket["impact"]:
            raise ValueError("重开影响记录冲突")
        impact = inline if inline is not None else ticket.get("impact", {})
        fresh = isinstance(claim, dict) and claim.get("requirements_digest") == digest
        if (not fresh or inline is not None or "impact" in ticket) and not (
                isinstance(impact, dict) and impact.get("requirements") == digest
                and (impact.get("action") in ("reverify", "unaffected")
                     or (fresh and impact.get("action") == "rework"))
                and _text(impact.get("reason"))):
            raise ValueError(f"须评估上游重开影响 {sorted(reopened)}")
    return _validate(snapshot.feature, record, digest,
                     sum(bool(line.strip()) for line in lines), context, final)


def verified_references(snapshot, issue):
    """Return checked references, or None when evidence cannot establish acceptance."""
    try:
        return _ticket(snapshot, issue, None, False)
    except (ValueError, OSError, RuntimeError, yaml.YAMLError):
        return None
