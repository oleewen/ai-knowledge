"""D07/D09 业务事实与交接。"""
import json

from modules.knowledge.federation.topology import for_bundle


def query_event(docs, identity, *, consumers=(), order=None, expected=(), reports=()):
    world = for_bundle(docs, consumers=consumers)
    gaps = [f"不可读 {root}" for root in world.consumer_roots - world.readable]

    def resolve(source, ref, kind):
        row, status, reason = world.target(source, ref)
        if status == "PASS" and row["valid"] and row["profile"]:
            p = row["profile"]
            if p.model_version == "v2" and p.hierarchy == kind:
                return row
        gaps.append(f"{ref} 需唯一有效 v2 {kind} 主定义 {reason}")

    anchor = resolve({"root": world.root}, identity, "BE")
    if not anchor or not anchor["profile"].handoff_conditions:
        return dict(status="UNVERIFIED", gaps=gaps or ["缺少 handoff_conditions"], established=False)
    fact = json.loads(anchor["profile"].handoff_conditions)
    producer = resolve(anchor, fact["producer"], "BS")
    objects = [ref for ref in fact["objects"] if resolve(anchor, ref, "BO")]
    topics = fact.get("topics", {})
    for topic in topics.values():
        for key in ("owner", "receiver"):
            resolve(anchor, topic[key], "BS")
    scenarios = {}
    signals = []
    for row in world.records:
        p = row["profile"]
        if not p or p.model_version != "v2":
            continue
        if p.hierarchy == "SCN" and p.handoff_conditions:
            receipt = json.loads(p.handoff_conditions)
            if receipt["event"] == identity and resolve(row, identity, "BE") == anchor:
                if resolve(row, p.id, "SCN") and resolve(row, receipt["receiver"], "BS"):
                    local = receipt.get("topic")
                    if local and topics.get(local, {}).get("receiver") != receipt["receiver"]:
                        gaps.append(f"{p.id} 交接主题或接收方不匹配 {local}")
                    else:
                        scenarios[p.id] = receipt
        if p.hierarchy == "EVT" and p.source_ref == identity:
            if resolve(row, p.id, "EVT") and resolve(row, identity, "BE") == anchor:
                signals.append(p.id)
    for local in topics:
        if not any(r.get("topic") == local for r in scenarios.values()):
            gaps.append(f"{local} 缺少接收确认")
    evidence = set(signals)
    if "credential" in fact:
        evidence.add(fact["credential"])
    required = set(expected)
    confirmed = {item for oid, event, item, state in reports
                 if oid == order and event in evidence and item in required and state == fact["condition"]}
    return dict(status="UNVERIFIED" if gaps else "PASS", gaps=gaps, confirmed=sorted(confirmed),
                producer=producer["id"] if producer else None, objects=objects,
                topics=topics, consumers=scenarios, signals=sorted(signals), impact=fact["impact"],
                established=bool(order and required and required == confirmed and producer
                                 and len(objects) == len(fact["objects"])))
