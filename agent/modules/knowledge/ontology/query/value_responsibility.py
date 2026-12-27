"""从企业库的正式 Markdown 主定义查询价值交付责任。"""
import json

from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.knowledge.ontology.model.source import relation_records, whitelisted_files
from .business_solution import value_stream_view


def query(enterprise, identity, stage_id=None):
    """Query a VC, VS, hosted stage, or affected stages for an EC."""
    chains, streams = {}, {}
    for path in whitelisted_files(enterprise):
        text = path.read_text(encoding="utf-8")
        match = frontmatter.FRONTMATTER_RE.match(text)
        if not match:
            continue
        meta = frontmatter.parse(match[1]).get("ontology", {})
        if meta.get("hierarchy") not in ("VC", "VS") or meta.get("model_version") == "v1":
            continue
        profile = parse_ontology_profile({"ontology": meta})
        if profile.id in chains or profile.id in streams:
            raise ValueError(f"{profile.id} 多个主定义")
        relations = relation_records(text[match.end():])
        if profile.hierarchy == "VC":
            children = [target for verb, target, _ in relations
                        if verb == "children" and target.startswith("VS-")]
            chains[profile.id] = dict(meta, children=children)
            continue
        parents = [target for verb, target, _ in relations
                   if verb == "parent" and target.startswith("VC-")]
        if len(parents) != 1:
            raise ValueError(f"{profile.id} 需要唯一 VC")
        streams[profile.id] = dict(meta, value_chain=parents[0], receiver=profile.target)
    if identity.startswith("EC-"):
        return _impact(identity, chains, streams)
    chain = streams[identity]["value_chain"] if identity in streams else identity
    view = _view(chains[chain], streams)
    if identity == chain and stage_id is None:
        return view
    stream = {s["id"]: s for s in view["streams"]}[identity]
    if stage_id is None:
        return stream
    return {s["id"]: s for s in stream["stages"]}[stage_id]


def _view(chain, streams):
    selected = [s for s in streams.values() if s["value_chain"] == chain["id"]]
    stages = [dict(stage, value_stream=s["id"]) for s in selected
              for stage in json.loads(s.get("stages", "[]"))]
    return value_stream_view(chain, selected, stages)


def _impact(identity, chains, streams):
    affected = []
    gaps = [] if streams else ["未读取价值流，依赖待核实"]
    for cid, chain in chains.items():
        for child in chain["children"]:
            if streams.get(child, {}).get("value_chain") != cid:
                gaps.append(f"{cid} 下的 {child} 未读取或归属不一致，依赖待核实")
    for stream in streams.values():
        sid = stream["id"]
        cid = stream["value_chain"]
        if cid not in chains:
            gaps.append(f"{sid} 所属 {cid} 待核实")
        stages = json.loads(stream.get("stages", "[]"))
        if not stages:
            gaps.append(f"{sid} 阶段待核实")
        for stage in stages:
            if "required_ec" not in stage:
                gaps.append(f"{sid}/{stage['id']} 所需能力待核实")
            elif identity in stage["required_ec"]:
                affected.append({
                    "value_chain": cid, "stream": sid, "stage": stage["id"],
                    "stream_owner": stream.get("end_to_end_owner") or stream.get("responsibility_org")
                    or stream.get("responsible_org"),
                })
    return {"affected_stages": affected, "status": "INCOMPLETE" if gaps else "PASS", "gaps": gaps}
