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
    managers = set()
    domain_stores = {}
    for row, p in rows:
        if anchor and not by_domain and p.hierarchy == "DD":
            if any(v == "maps_to" and t == identity for v, t, _ in row["edges"]):
                if resolve(row, identity, "BO") == anchor and resolve(row, p.id, "DD"):
                    managers.add(p.id)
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
        refs = {t for v, t, _ in row["edges"] if v in ("implements_to", "parent") and t.startswith("DS-")}
        if p.store_ref:
            refs.add(p.store_ref)
        stores = sorted(ref for ref in refs if resolve(row, ref, "DS"))
        if domain:
            domain_stores.setdefault(domain["id"], set()).update(stores)
        entities[p.id] = dict(domain=p.data_domain_ref, stores=stores, library=str(row["root"]),
                              main_library=str(domain["root"]) if domain else None,
                              groups=json.loads(p.attribute_group or "{}"))
        entities[p.id].update(physical={}, projection=p.projection_kind)

    if not by_domain and (entities or managers) and len(managers) != 1:
        gaps.append(f"{identity} 需唯一主要 DD，已核实 {sorted(managers)}")
    physical = {}
    fields = {}
    exemptions = {}
    mapped = {}
    for row, p in rows:
        if p.hierarchy not in ("TBL", "PDS"):
            continue
        refs = {t for v, t, _ in row["edges"] if v in ("implements_to", "parent")}
        refs.add(p.projection_target)
        if p.exemption_reason and not any(refs):
            exemptions[p.id] = p.exemption_reason
        for eid in refs.intersection(entities):
            if resolve(row, eid, "ENT"):
                access = physical.setdefault(p.id, {"read": [], "write": []})
                entities[eid]["physical"][p.id] = access
                mapped.setdefault(p.id, set()).add(eid)
        if p.field_evidence and p.id in mapped:
            for column, source in json.loads(p.field_evidence).items():
                eid, group = source.split(".", 1)
                if eid not in refs or (eid in entities and group not in entities[eid]["groups"]):
                    gaps.append(f"{p.id}.{column} 无法核实 {source}")
                elif eid in mapped[p.id]:
                    fields.setdefault(p.id, {})[column] = source

    requirements = {}
    for _, p in rows:
        if p.hierarchy == "AC":
            requirements[p.id] = {entry for entry in p.data_evidence if isinstance(entry, str)
                                  and entry.partition(":")[2] in entities}
    comparisons = {}
    for row, p in rows:
        if p.hierarchy != "AS":
            continue
        actual = set()
        for entry in p.data_evidence:
            mode, _, target = str(entry).partition(":")
            if target in physical and mode in ("read", "write"):
                if resolve(row, target, target.split("-", 1)[0]):
                    physical[target][mode].append(p.id)
                    actual.update(f"{mode}:{eid}" for eid in mapped[target])
        for verb, ac, _ in row["edges"]:
            if verb != "implements_to" or ac not in requirements:
                continue
            required = requirements[ac]
            if (actual or required) and resolve(row, ac, "AC"):
                comparisons.setdefault(p.id, {})[ac] = dict(
                    required=sorted(required), actual=sorted(actual),
                    missing=sorted(required - actual), unexpected=sorted(actual - required))
    return dict(fields=fields, exemptions=exemptions, access=comparisons,
                primary_domain=next(iter(managers)) if len(managers) == 1 else None,
                domain_stores={dd: sorted(stores) for dd, stores in domain_stores.items()},
                models=sorted(models), unknown_domains=unknown_domains,
                status="UNVERIFIED" if gaps else "PASS", gaps=sorted(set(gaps)), entities=entities)
