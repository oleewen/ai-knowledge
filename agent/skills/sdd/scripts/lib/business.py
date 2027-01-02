"""Business ticket metadata and Markdown integrity checks."""
import hashlib
import json
import re

HEADING = "SDD 设计快照 v2"
FIELDS = {"source", "version", "shared", "behaviors"}
REQUIRED = {"目标", "需求", "接口变化", "数据变化", "共享约束", "前置", "验证预期"}


def identifier(value):
    return isinstance(value, str) and bool(value) and not any(c.isspace() for c in value)


def validate(source):
    if not isinstance(source, dict) or source.keys() != FIELDS:
        raise ValueError("业务快照仅允许来源、版本、共享版本和行为引用")
    shared, behaviors = source["shared"], source["behaviors"]
    if (not isinstance(shared, dict) or not isinstance(behaviors, dict) or not behaviors
            or not all(map(identifier, [source["source"], source["version"], *shared,
                                        *shared.values(), *behaviors]))):
        raise ValueError("业务快照来源、版本或引用无效")
    if any(not re.fullmatch(r"v[0-9]+(?:\.[0-9]+)*", v) for v in shared.values()):
        raise ValueError("共享约束版本未知，须明确数字修订版")
    for refs in behaviors.values():
        if (not isinstance(refs, list) or not refs or not all(map(identifier, refs))
                or len(set(refs)) != len(refs)):
            raise ValueError("设计章节引用缺失或重复")


def trailer(source, body):
    validate(source)
    raw = json.dumps(source, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(body.replace("\r\n", "\n").replace("\r", "\n").encode()).hexdigest()
    metadata = hashlib.sha256(raw.encode()).hexdigest()
    return f"### {HEADING}\n\nSDD-Snapshot-v2 {digest} {metadata} {raw}"


def read(content, left, right, headings, visible):
    names = [h["heading"] for h in headings]
    if (not names or names[-1] != HEADING or len(names) != len(set(names))
            or not REQUIRED <= set(names)):
        raise ValueError("业务票章节缺失、重复或快照位置错误")
    for h in headings[:-1]:
        section = visible[h["start_byte"] - left:h["end_byte"] - left]
        prose = section.partition(b"\n")[2].decode().strip()
        if h["heading"] == "共享约束":
            shared = prose.splitlines()
        if not prose:
            raise ValueError(f"业务票章节为空 {h['heading']}")
    offset = headings[-1]["start_byte"]
    body = content[left:offset].decode().replace("\r\n", "\n")
    tail = content[offset:right].decode().replace("\r\n", "\n").rstrip("\n")
    source = json.loads(tail.split("\n")[-1].split(" ", 3)[-1])
    if (not body.startswith("\n\n") or not body.endswith("\n\n")
            or tail != trailer(source, body[2:-2])):
        raise ValueError("业务快照或正文摘要不匹配")
    for key, version in source["shared"].items():
        entries = [line.split() for line in shared if line.split()[:1] == [key]]
        if len(entries) != 1 or len(entries[0]) < 3 or entries[0][1] != version:
            raise ValueError(f"共享约束 {key} 正文缺失或版本冲突")
    return source


def coverage(confirmed, tickets, new_ids):
    reasons = {"joint", "deferred", "delivered"}
    if not isinstance(confirmed, dict):
        raise ValueError("确认范围须为对象")
    validate({k: v for k, v in confirmed.items() if k not in reasons})
    expected = confirmed["behaviors"].copy()
    assigned = set()
    for kind in sorted(reasons):
        evidence = confirmed.get(kind, {})
        if (not isinstance(evidence, dict) or evidence.keys() - expected.keys()
                or assigned.intersection(evidence) or not all(map(identifier, evidence.values()))):
            raise ValueError(f"{kind} 须提供互不冲突的范围和独立依据")
        assigned.update(evidence)
        if kind != "joint":
            for name in evidence:
                del expected[name]
    report = {name: {} for name in expected}
    for ticket in tickets:
        source = ticket.snapshot
        key = ticket.header["id"]
        if not source or "behaviors" not in source:
            if key in new_ids:
                raise ValueError("业务票缺少 v2 快照")
            continue
        behaviors = source["behaviors"]
        if key not in new_ids:
            if source["source"] != confirmed["source"]:
                continue
            behaviors = {name: refs for name, refs in behaviors.items() if name in expected}
            if not behaviors:
                continue
        if ticket.header["type"] != "task" or any(
                source[k] != confirmed[k] for k in ("source", "version", "shared")):
            raise ValueError(f"业务票 {key} 类型、来源、版本或共享约束不符")
        for name, refs in behaviors.items():
            if name not in expected or set(refs) - set(expected[name]):
                raise ValueError(f"业务票 {key} 未知行为或章节 {name} {refs}")
            if report[name] and name not in confirmed.get("joint", {}):
                raise ValueError(f"行为 {name} 重复责任")
            report[name][key] = refs
    for name, refs in expected.items():
        missing = set(refs).difference(*report[name].values())
        if missing:
            raise ValueError(f"行为 {name} 缺少设计引用 {sorted(missing)}")
    return report
