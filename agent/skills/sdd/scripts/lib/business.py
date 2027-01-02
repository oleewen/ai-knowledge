"""Business ticket metadata and Markdown integrity checks."""
import hashlib
import json
import re

VERSION = re.compile(r"v[0-9]+(?:\.[0-9]+)*")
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
    if any(not VERSION.fullmatch(v) for v in shared.values()):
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
    texts = {}
    declared = source["shared"]
    if not declared and len(shared) == 1 and re.fullmatch(r"无(?:共享约束)?[。.]?", shared[0]):
        return source, texts
    for line in shared:
        parts = line.split(maxsplit=2)
        if not parts:
            continue
        key = parts[0]
        if key not in declared:
            raise ValueError(f"共享约束 {key} 未在快照声明")
        if key in texts or len(parts) != 3 or parts[1] != declared[key]:
            raise ValueError(f"共享约束 {key} 正文重复、缺失或版本冲突")
        texts[key] = parts[2].rstrip()
    missing = declared.keys() - texts.keys()
    if missing:
        raise ValueError(f"共享约束 {sorted(missing)} 正文缺失")
    return source, texts


def _revisions(feature):
    from .tickets import outside_fences, parse_markdown

    path = feature / "design.md"
    if not path.exists():
        return {}
    content = path.read_bytes()
    latest = {}
    for line in outside_fences(content, parse_markdown(content)).decode().splitlines():
        if line.startswith("SDD-Revision "):
            record = json.loads(line.removeprefix("SDD-Revision "))
            if (not isinstance(record, dict) or not identifier(record.get("source"))
                    or not isinstance(record.get("shared"), dict)):
                raise ValueError("设计修订格式无效")
            for key in record["shared"]:
                latest[record["source"], key] = record
    return latest


def _compatible(record, key, versions):
    from .change import _verified_decision

    if not record or not all(isinstance(record.get(k), str) and record[k].strip()
                             for k in ("reviewer", "authorization", "diff")):
        return False
    pair = record["shared"][key]
    designs = record.get("versions")
    decisions = record.get("decisions")
    if (not isinstance(pair, list) or len(pair) != 2 or not all(map(identifier, pair))
            or not versions.keys() <= set(pair) or not isinstance(decisions, dict)
            or not isinstance(designs, list) or len(designs) != 2):
        return False
    for version, design in zip(pair, designs):
        for issue, actual in versions.get(version, {}).items():
            if actual != design:
                return False
            if version == pair[0]:
                entry = decisions.get(issue)
                if not _verified_decision(entry) or entry[0] != "unaffected":
                    return False
    return True


def check_shared(feature, tickets, *, pending=None):
    consumers = {}
    known = {}
    for ticket in tickets:
        meta = ticket.snapshot
        for key, text in ticket.shared_text.items():
            version = meta["shared"][key]
            versions = consumers.setdefault((meta["source"], key), {})
            versions.setdefault(version, {})[ticket.header["id"]] = meta["version"]
            ref = (meta["source"], key, version)
            if known.setdefault(ref, text) != text:
                raise ValueError(f"共享约束同版本正文冲突 {key} {version}")
    revisions = _revisions(feature) if consumers else {}
    legacy = {}
    for (source, key), versions in consumers.items():
        record = revisions.get((source, key))
        if record is None and len(versions) == 1:
            continue
        # A recorded revision may precede the rewrite of its old consumers.
        if pending and record and source == pending["source"]:
            pair = pending["shared"].get(key)
            if (isinstance(pair, list) and len(pair) == 2
                    and pair == record["shared"][key] and list(versions) == pair[:1]):
                continue
        if not _compatible(record, key, versions):
            raise ValueError(f"共享约束 {key} 跨版本兼容性未核实")
        previous, current = record["shared"][key]
        for issue in versions.get(previous, {}):
            legacy.setdefault(issue, {})[key] = (current, record["versions"][1])
    return legacy


def coverage(confirmed, tickets, new_ids, legacy):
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
            if key in legacy:
                # Compare only verified changes without rewriting the old snapshot.
                shared = source["shared"].copy()
                for constraint, (version, design) in legacy[key].items():
                    if design != confirmed["version"]:
                        raise ValueError(f"业务票 {key} 兼容依据与确认版本不符")
                    shared[constraint] = version
                source = dict(source, version=confirmed["version"], shared=shared)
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
