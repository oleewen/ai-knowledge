"""从企业库的正式 Markdown 主定义查询价值交付责任。"""
import json
import re

from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.knowledge.ontology.model.source import whitelisted_files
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
        if profile.hierarchy == "VC":
            chains[profile.id] = meta
            continue
        section = re.search(r"^## 关系[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        parents = re.findall(r"^-\s*parent:\s*\[?(VC-[\w-]+)", section[1], re.M) if section else []
        if len(parents) != 1:
            raise ValueError(f"{profile.id} 需要唯一 VC")
        streams[profile.id] = dict(meta, value_chain=parents[0], receiver=profile.target)
    if identity.startswith("EC-"):
        return {"affected_stages": [
            {"stream": stream["id"], "stage": stage["id"],
             "stream_owner": stream["responsibility_org"]}
            for chain in chains.values()
            for stream in _view(chain, streams)["streams"]
            for stage in stream["stages"] if identity in (stage["required_ec"] or [])
        ]}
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
