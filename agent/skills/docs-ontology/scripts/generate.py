#!/usr/bin/env python3
"""docs-ontology 生成器：从 4 个 SSOT 的内嵌 JSON 块派生 vocabulary.ttl 与 shapes.ttl。

只读 Markdown（事实源），产物写入 agent/semantics/schema/ontology/（TBox，跟踪）。
`--perspective` 只给该视角的 NodeShape 发 `sh:targetClass`（分阶段门禁用）；缺省全量。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

import json
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, XSD

AK = Namespace("https://ai-knowledge.local/ontology#")
SH = Namespace("http://www.w3.org/ns/shacl#")

REPO_ROOT = Path(__file__).resolve().parents[4]
ONT_DIR = REPO_ROOT / "agent/semantics/schema/ontology"

SCHEMA_FILES = {
    "vocabulary": REPO_ROOT / "agent/semantics/governance/glossary.md",
    "relations": REPO_ROOT / "agent/semantics/schema/relations.md",
    "cardinality": REPO_ROOT / "agent/semantics/governance/governance.md",
    "fields": REPO_ROOT / "agent/semantics/schema/perspective-meta.md",
}


def source_hash() -> str:
    """4 个 SSOT 的内容 sha256（顺序固定）。"""
    h = hashlib.sha256()
    for tag in ("vocabulary", "relations", "cardinality", "fields"):
        h.update(SCHEMA_FILES[tag].read_bytes())
        h.update(b"\0")
    return h.hexdigest()

PERSPECTIVE_LABEL = {
    "business": "业务视角", "product": "产品视角", "application": "应用视角",
    "data": "数据视角", "technical": "技术视角",
}
LAYER_LABEL = {
    "company": "公司", "solution": "解决方案", "system": "系统", "application": "应用",
}


def extract_block(path: Path, tag: str) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"<!-- ai-knowledge:schema:" + tag + r" -->\s*```json\s*\n(.*?)```", text, re.S)
    if not m:
        raise SystemExit(f"[FAIL] 未找到 schema 块 {tag} @ {path}")
    return json.loads(m.group(1))


def hierarchy_perspective(vocab: dict) -> dict[str, str]:
    m = {}
    for t in vocab["types"]:
        m[t["hierarchy"]] = t["perspective"]
        for lv in t.get("levels", []):
            m[f"{t['hierarchy']}-L{lv['level']}"] = t["perspective"]
    return m


def build_vocabulary(vocab: dict, relations: dict) -> Graph:
    g = Graph()
    for ns, prefix in ((RDF, "rdf"), (RDFS, "rdfs"), (AK, "ak"), (XSD, "xsd")):
        g.bind(prefix, ns)

    for p in vocab["perspectives"]:
        cls = AK[p.capitalize() + "Perspective"]
        g.add((cls, RDF.type, RDFS.Class))
        g.add((cls, RDFS.label, Literal(PERSPECTIVE_LABEL[p], lang="zh")))

    for l in vocab["layers"]:
        cls = AK[l.capitalize() + "Layer"]
        g.add((cls, RDF.type, RDFS.Class))
        g.add((cls, RDFS.label, Literal(LAYER_LABEL[l], lang="zh")))

    g.add((AK.Entity, RDF.type, RDFS.Class))
    g.add((AK.Entity, RDFS.label, Literal("知识实体", lang="zh")))

    for t in vocab["types"]:
        cls = AK[t["hierarchy"]]
        g.add((cls, RDF.type, RDFS.Class))
        g.add((cls, RDFS.subClassOf, AK.Entity))
        g.add((cls, RDFS.label, Literal(t["label"], lang="zh")))
        g.add((cls, AK.type, Literal(t["type"])))
        g.add((cls, AK.perspective, AK[t["perspective"].capitalize() + "Perspective"]))
        if "layer" in t:
            g.add((cls, AK.layer, AK[t["layer"].capitalize() + "Layer"]))
        # BSD 三层：声明 ak:BSD-L1/L2/L3 子类，供 sh:class / NodeShape 引用
        for lv in t.get("levels", []):
            sub = AK[f"{t['hierarchy']}-L{lv['level']}"]
            g.add((sub, RDF.type, RDFS.Class))
            g.add((sub, RDFS.subClassOf, cls))
            g.add((sub, AK.level, Literal(lv["level"], datatype=XSD.integer)))
            g.add((sub, AK.layer, AK[lv["layer"].capitalize() + "Layer"]))

    for v in relations["verbs"]:
        prop = AK[v["verb"]]
        g.add((prop, RDF.type, RDF.Property))
        g.add((prop, AK.reverse, AK[v["reverse"]]))
        g.add((prop, RDFS.comment, Literal(v["note"], lang="zh")))
    return g


def build_shapes(fields: dict, cardinality: dict, scope: str | None) -> Graph:
    g = Graph()
    for ns, prefix in ((RDF, "rdf"), (RDFS, "rdfs"), (AK, "ak"), (SH, "sh"), (XSD, "xsd")):
        g.bind(prefix, ns)

    for hier, spec in fields["fields"].items():
        # 分阶段：scope 指定时只发该视角 NodeShape（targetClass）；其余类仍可被 sh:class 引用但无 targetClass
        shape = AK[hier + "Shape"]
        g.add((shape, RDF.type, SH.NodeShape))
        g.add((shape, SH.targetClass, AK[hier]))
        g.add((shape, RDFS.label, Literal(hier, lang="zh")))

        def add_property(field: str, required: bool):
            target = None
            if "→" in field:
                field, target = field.split("→", 1)
            p = AK[field]
            ps = URIRef(f"{shape}#{field}")
            g.add((ps, RDF.type, SH.PropertyShape))
            g.add((ps, SH.path, p))
            if required:
                g.add((ps, SH.minCount, Literal(1)))
            if target:
                g.add((ps, SH["class"], AK[target]))
            g.add((shape, SH.property, ps))

        for f in spec.get("required", []):
            add_property(f, True)
        for f in spec.get("optional", []):
            add_property(f, False)
        # forbidden：sh:not [ sh:property [ sh:path verb ; (sh:class target)? ] ]
        for f in spec.get("forbidden", []):
            verb, target = (f.split("→", 1) + [None])[:2] if "→" in f else (f, None)
            ns = URIRef(f"{shape}#not_{verb}")
            g.add((ns, RDF.type, SH.NodeShape))
            nps = URIRef(f"{ns}#{verb}")
            g.add((nps, RDF.type, SH.PropertyShape))
            g.add((nps, SH.path, AK[verb]))
            g.add((nps, SH.minCount, Literal(1)))
            if target:
                g.add((nps, SH["class"], AK[target]))
            g.add((ns, SH.property, nps))
            g.add((shape, SH["not"], ns))

    # 元级禁则：跨层回写（SPARQL 约束；目标层低于宿主层时不得登记反向边）
    ns = AK["NoCrossLayerWritebackShape"]
    g.add((ns, RDF.type, SH.NodeShape))
    g.add((ns, SH.targetClass, AK.Entity))
    g.add((ns, RDFS.label, Literal("跨层回写禁则", lang="zh")))
    cons = URIRef(f"{ns}#constraint")
    g.add((cons, RDF.type, SH.SPARQLConstraint))
    g.add((cons, SH.message, Literal("跨层回写禁则：目标首次定义层低于宿主层时，宿主不得登记反向边", lang="zh")))
    g.add((ns, SH.sparql, cons))
    AKU = "https://ai-knowledge.local/ontology#"
    select = (
        "SELECT $this ?path ?target WHERE { "
        "$this ?path ?target . "
        "$this <" + AKU + "layerRank> ?hostRank . "
        "?target <" + AKU + "layerRank> ?targetRank . "
        "FILTER(?path IN (<" + AKU + "children>, <" + AKU + "implemented_by>, <" + AKU + "mapped_by>, "
        "<" + AKU + "supported_by>, <" + AKU + "used_by>, <" + AKU + "depended_by>)) "
        "FILTER(?targetRank > ?hostRank) }"
    )
    g.add((cons, SH.select, Literal(select)))

    # cardinality：one_to_one / exactly_one -> sh:maxCount 1；exactly_one 补 minCount 1
    card = cardinality.get("cardinality", {})
    for rule in card.get("one_to_one", []):
        ps = URIRef(f"{AK[rule['source'] + 'Shape']}#{rule['verb']}")
        if (ps, RDF.type, SH.PropertyShape) in g:
            g.add((ps, SH.maxCount, Literal(1)))
    for rule in card.get("exactly_one", []):
        ps = URIRef(f"{AK[rule['source'] + 'Shape']}#{rule['verb']}")
        if (ps, RDF.type, SH.PropertyShape) in g:
            g.add((ps, SH.minCount, Literal(1)))
            g.add((ps, SH.maxCount, Literal(1)))

    return g


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--perspective", choices=sorted(PERSPECTIVE_LABEL), default=None,
                    help="只给该视角的 NodeShape 发 sh:targetClass（缺省全量）")
    args = ap.parse_args()

    vocab = extract_block(SCHEMA_FILES["vocabulary"], "vocabulary")
    relations = extract_block(SCHEMA_FILES["relations"], "relations")
    cardinality = extract_block(SCHEMA_FILES["cardinality"], "cardinality")
    fields = extract_block(SCHEMA_FILES["fields"], "fields")

    hp = hierarchy_perspective(vocab)

    ONT_DIR.mkdir(parents=True, exist_ok=True)

    vg = build_vocabulary(vocab, relations)
    vg.serialize(destination=str(ONT_DIR / "vocabulary.ttl"), format="turtle")

    sg = build_shapes(fields, cardinality, None)
    for hier in fields["fields"]:
        persp = hp.get(hier)
        if persp:
            sg.add((AK[hier + "Shape"], AK.perspective, AK[persp.capitalize() + "Perspective"]))
    # 分阶段 targetClass：仅切片视角的类获得 targetClass
    if args.perspective:
        for hier in fields["fields"]:
            if hp.get(hier) != args.perspective:
                sg.remove((AK[hier + "Shape"], SH.targetClass, None))
    src = source_hash()
    sg.add((AK.Ontology, AK.sourceHash, Literal(src)))
    ttl = sg.serialize(format="turtle")
    (ONT_DIR / "shapes.ttl").write_text(f"# source-hash: {src}\n{ttl}", encoding="utf-8")

    n_classes = len(vocab["types"])
    n_verbs = len(relations["verbs"])
    n_shapes = len(fields["fields"])
    scope_note = f"，targetClass 范围={args.perspective}" if args.perspective else "（全量）"
    print(f"[OK] vocabulary.ttl: {n_classes} classes, {n_verbs} verbs")
    print(f"[OK] shapes.ttl: {n_shapes} NodeShapes{scope_note}")
    print(f"[OK] 输出目录: {ONT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
