"""D07/D09 从 BO 反查已声明的数据归属及物理实现。"""
import json

from modules.knowledge.federation.topology import for_bundle


def query_lineage(docs, identity, *, consumers=()):
    world = for_bundle(docs, consumers=consumers)
    gaps = [f"消费库不可读: {root}" for root in world.consumer_roots - world.readable]
    entities = {}
    models = []
    unknown_domains = {}

    definitions = {}
    for record in world.records:
        if not record["valid"]:
            meta = record["meta"].get("ontology", record["meta"])
            if isinstance(meta, dict) and identity in (
                    meta.get("business_object_ref"), meta.get("data_domain_ref")):
                gaps.append(f'{record["id"]} 主定义校验失败: {record["path"]}')
        if record["layer"] == "system" and str(record["id"]).startswith("DD-"):
            definitions.setdefault(record["id"], []).append(str(record["path"]))

    def resolve(source, ref, kind):
        if kind == "DD" and len(definitions.get(ref, [])) > 1:
            gaps.append(f"{ref} 重复主定义: {sorted(definitions[ref])}")
            return None
        row, status, reason = world.target(source, ref)
        if (status == "PASS" and row["valid"] and row["profile"]
                and row["profile"].model_version == "v2" and row["profile"].hierarchy == kind):
            return row
        gaps.append(f"{ref}: {reason}，需唯一 v2 {kind} 主定义")
        return None

    by_domain = identity.startswith("DD-")
    kind = "DD" if by_domain else "BO"
    anchor = resolve({"root": world.root}, identity, kind)
    rows = [(r, r["profile"]) for r in world.records if r["valid"] and r["profile"]
            and r["profile"].model_version == "v2"]
    for row, p in rows:
        if not anchor or p.hierarchy not in ("AGG", "DE", "VO", "ENT"):
            continue
        if by_domain:
            if p.hierarchy != "ENT" or p.data_domain_ref != identity:
                continue
        elif p.business_object_ref != identity and ("maps_to", identity) not in {
                (v, t) for v, t, _ in row["edges"]}:
            continue
        if not by_domain and resolve(row, identity, kind) != anchor:
            continue
        if p.hierarchy != "ENT":
            models.append(p.id)
            continue
        domain = resolve(row, p.data_domain_ref, "DD") if p.data_domain_ref else None
        if not domain:
            unknown_domains.setdefault(p.data_domain_ref, []).append(p.id)
            if not p.data_domain_ref:
                gaps.append(f"{p.id}: 未声明 DD")
        stores = [p.store_ref] if p.store_ref and resolve(row, p.store_ref, "DS") else []
        entities[p.id] = dict(domain=p.data_domain_ref, stores=stores, library=str(row["root"]),
                              main_library=str(domain["root"]) if domain else None,
                              groups=json.loads(p.attribute_group or "{}"))
        entities[p.id].update(physical={}, projection=p.projection_kind)

    physical = {}
    for row, p in rows:
        if p.hierarchy not in ("TBL", "PDS"):
            continue
        refs = {t for v, t, _ in row["edges"] if v in ("implements_to", "parent")}
        refs.add(p.projection_target)
        for eid in refs.intersection(entities):
            if resolve(row, eid, "ENT"):
                access = physical.setdefault(p.id, {"read": [], "write": []})
                entities[eid]["physical"][p.id] = access
    for row, p in rows:
        if p.hierarchy not in ("API", "AC", "MS"):
            continue
        for entry in p.data_evidence:
            mode, _, target = str(entry).partition(":")
            if target in physical and mode in ("read", "write"):
                if resolve(row, target, target.split("-", 1)[0]):
                    physical[target][mode].append(p.id)
    return dict(models=sorted(models), unknown_domains=unknown_domains,
                status="UNVERIFIED" if gaps else "PASS", gaps=sorted(set(gaps)), entities=entities)
