"""企业业务解决方案的建库与阶段分配契约。"""
import json

from .edge_rules import ec_domain


def assignments(bs):
    raw = bs.get("ec_assignments") or "[]"
    try:
        rows = json.loads(raw) if isinstance(raw, str) else None
    except ValueError as exc:
        raise ValueError("能力分配 JSON 无效") from exc
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("能力分配必须为 JSON 对象数组")
    if any(row.get("bs", bs.get("id")) != bs.get("id") for row in rows):
        raise ValueError("能力分配只能由所属 BS 声明")
    return rows


def prerequisites(bs, records):
    missing = []
    owners = [bs[k] for k in ("responsibility_org", "responsible_org") if bs.get(k) is not None]
    if not bs.get("responsibility_org"):
        missing.append("缺少 BS 主责组织")
    elif len(owners) != 1 or not _text(owners[0]):
        missing.append("BS 主责组织必须唯一")
    for key, label in (("service_scope", "目标范围"), ("effective_standard", "有效企业标准")):
        if not _text(bs.get(key)):
            missing.append("缺少" + label)
    bindings = [bs[k] for k in ("library_binding", "library_id") if bs.get(k) is not None]
    if len(bindings) > 1 or not all(map(_text, bindings)):
        missing.append("BS 逻辑库必须唯一")
    elif bindings:
        for eid, other in records.items():
            if (eid != bs["id"] and other.get("hierarchy") == "BS"
                    and bindings[0] in (other.get("library_binding"), other.get("library_id"))):
                missing.append(f"业务库 {bindings[0]} 被多个 BS 绑定")
    for bu in bs.get("applies_to_bu") or []:
        if not _text(bu) or records.get(bu, {}).get("hierarchy") != "BU":
            missing.append(f"缺少参与 BU {bu}")
    rows = assignments(bs)
    if not any(row.get("role") in ("主责", "协同") for row in rows):
        missing.append("缺少能力分配")
    missing.extend(assignment_problems(rows, records))
    stages = stages_by_id(records)
    handoff = True
    for row in rows:
        ec = row.get("ec")
        applicable = [stage for key, stage in stages.items() if _matches(key, stage, row)]
        if not applicable:
            missing.append(f"缺少适用阶段 {ec}")
        elif not all(_text(stage.get("handoff")) for stage in applicable):
            handoff = False
    if not handoff:
        missing.append("缺少交接")
    return missing


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def assignment_problems(rows, records):
    for row in rows:
        ec = row.get("ec")
        if "domain" in row:
            yield f"分配不得重复登记责任领域 {row['domain']}"
        elif not valid_assignment(row):
            yield f"能力分配不完整 {ec}"
        elif records is not None and not ec_domain(ec, records):
            yield f"能力分配缺少适用领域 {ec}"


def domain_summary(rows, records):
    roles = {"主责": set(), "协同": set(), "使用": set()}
    for row in rows:
        if valid_assignment(row):
            domain = ec_domain(row["ec"], records)
            if domain:
                roles[row["role"]].add(domain)
    return {"primary": sorted(roles["主责"]), "collaborators": sorted(roles["协同"]),
            "usage": sorted(roles["使用"]), "assumed": sorted(roles["主责"] | roles["协同"])}


def valid_assignment(row):
    return ("domain" not in row
            and all(_text(row.get(k)) for k in ("ec", "scope", "organization", "service_users", "requirement"))
            and ("vss" not in row or _text(row["vss"]))
            and row.get("role") in ("主责", "协同", "使用"))


def stages_by_id(records):
    stages = {}
    for sid, meta in records.items():
        if meta.get("hierarchy") != "VS":
            continue
        raw = meta.get("stages") or "[]"
        items = json.loads(raw) if isinstance(raw, str) else None
        if not isinstance(items, list):
            raise ValueError(f"{sid} 阶段必须为数组")
        for stage in items:
            if not isinstance(stage, dict) or not _text(stage.get("id")):
                raise ValueError(f"{sid} 缺少阶段标识")
            key = f"{sid}#{stage['id']}"
            if key in stages:
                raise ValueError(f"{key} 阶段重复")
            stages[key] = stage
    return stages


def _matches(key, stage, row):
    required = stage.get("required_ec")
    return (isinstance(required, list) and row.get("ec") in required
            and stage.get("service_scope") == row.get("scope")
            and row.get("vss", key) == key)
