"""从已读取的联邦范围查询业务对象与单侧引用。"""
import json

from modules.knowledge.federation.topology import for_bundle
from modules.knowledge.ontology.query.business_solution import business_object_view


def query_object(docs, identity, *, consumers=()):
    world = for_bundle(docs, consumers=consumers)
    row, status, evidence = world.target({"root": world.root}, identity)
    if (status != "PASS" or not row["valid"] or not row["profile"]
            or row["profile"].model_version != "v2" or row["profile"].hierarchy != "BO"):
        return {"id": identity, "status": "UNVERIFIED", "gaps": [evidence]}
    profile = row["profile"]
    extensions = json.loads(profile.local_extensions or "[]")
    bo = dict(vars(profile), attributes=json.loads(profile.attributes or "[]"),
              states=json.loads(profile.states or "[]"),
              transitions=json.loads(profile.transitions or "[]"))
    references, users = set(), set()
    gaps = [f"消费库不可读: {root}" for root in sorted(world.consumer_roots - world.readable)]
    for bs in [profile.main_definition_bs, *(ext["bs"] for ext in extensions)]:
        target, status, reason = world.target(row, bs)
        if status != "PASS" or not target["valid"]:
            gaps.append(f"{bs}: {reason}")
    for source in world.records:
        if not source["valid"] or source["meta"].get("hierarchy") != "BO":
            continue
        for verb, ref, _ in source["edges"]:
            if verb != "maps_to" or not ref.startswith("BO-"):
                continue
            target, status, reason = world.target(source, ref)
            if status != "PASS" or not target["valid"]:
                if source["id"] == identity or ref == identity:
                    gaps.append(f"{ref}: {reason}")
            elif source["id"] == identity:
                references.add(ref)
            elif ref == identity:
                users.add(source["id"])
    result = business_object_view(bo, extensions, [{"id": ref} for ref in sorted(references)])
    result.update(identity_fields=profile.identity_fields, references=sorted(references),
                  consumers=sorted(users))
    if gaps:
        result["status"] = "UNVERIFIED"
        result["gaps"].extend(gaps)
    return result
