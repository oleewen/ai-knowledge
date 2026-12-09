#!/usr/bin/env python3
"""docs-ontology 校验：从实体 Markdown 构建 ABox，用 shapes.ttl 跑 pyshacl。

支持单视角或全视角；BFS 只递归当前视角实体，关系目标仅定型不展开（供 sh:class 解析）。
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import yaml
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, XSD

SH = Namespace("http://www.w3.org/ns/shacl#")
from pyshacl import validate as shacl_validate

AK = Namespace("https://ai-knowledge.local/ontology#")

REPO_ROOT = Path(__file__).resolve().parents[4]
ONT_DIR = REPO_ROOT / "agent/semantics/schema/ontology"
SSOT_FILES = [
    REPO_ROOT / "agent/semantics/governance/glossary.md",
    REPO_ROOT / "agent/semantics/schema/relations.md",
    REPO_ROOT / "agent/semantics/governance/governance.md",
    REPO_ROOT / "agent/semantics/schema/perspective-meta.md",
]


def source_hash() -> str:
    h = hashlib.sha256()
    for p in SSOT_FILES:
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()
SLICE_PERSPECTIVE = "data"
LAYER_RANK = {"company": 0, "solution": 1, "system": 2, "application": 3}

REL_LINE = re.compile(r"^\s*-\s*([a-z_]+)\s*:\s*(.*)$")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")


def read_frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return None
    try:
        return yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None


def iter_entity_files() -> list[tuple[Path, dict]]:
    out = []
    for layer in ("company", "solution", "system", "application"):
        root = REPO_ROOT / layer / "knowledge"
        if not root.exists():
            continue
        for p in root.rglob("*.md"):
            if "chapters" in p.parts or "overview" in p.parts:
                continue
            fm = read_frontmatter(p)
            if fm and fm.get("hierarchy") and fm.get("id"):
                out.append((p, fm))
    return out


def extract_targets(s: str) -> list[str]:
    ids = []
    for token in re.split(r"[,\s]+", s.strip()):
        token = token.strip()
        if not token:
            continue
        lk = LINK.search(token)
        tid = lk.group(1) if lk else token
        ids.append(tid.split("/")[-1])
    return ids


def parse_relations(text: str) -> list[tuple[str, str]]:
    out = []
    in_body = False
    current_verb = None
    for raw in text.splitlines():
        stripped = raw.strip()
        if raw.startswith("## "):
            in_body = stripped in ("## 关系", "## 跨视角")
            current_verb = None
            continue
        if not in_body:
            continue
        m = REL_LINE.match(raw)
        if m:
            current_verb = m.group(1)
            rest = m.group(2).strip()
            if rest:
                for tid in extract_targets(rest):
                    out.append((current_verb, tid))
            continue
        if current_verb and stripped.startswith("- "):
            for tid in extract_targets(stripped[2:]):
                out.append((current_verb, tid))
    return out


def build_abox(entities: list[tuple[Path, dict]], slice_perspective: str) -> Graph:
    g = Graph()
    g.bind("ak", AK)
    by_id = {fm["id"]: fm for _, fm in entities}
    path_by_id = {fm["id"]: p for p, fm in entities}

    queue = [fm for _, fm in entities if fm.get("perspective") == slice_perspective]
    seen: set[str] = set()
    typed: set[str] = set()

    def type_node(fm: dict):
        if fm["id"] in typed:
            return
        typed.add(fm["id"])
        node = AK[fm["id"]]
        g.add((node, RDF.type, AK.Entity))
        g.add((node, RDF.type, AK[fm["hierarchy"]]))
        rank = LAYER_RANK.get(fm.get("layer_scope"))
        if rank is not None:
            g.add((node, AK.layerRank, Literal(rank, datatype=XSD.integer)))
        if fm["hierarchy"] == "BSD" and "level" in fm:
            g.add((node, RDF.type, AK[f"BSD-L{fm['level']}"]))
        if "level" in fm:
            g.add((node, AK.level, Literal(fm["level"], datatype=XSD.integer)))
        g.add((node, AK.id, Literal(fm["id"])))

    while queue:
        fm = queue.pop(0)
        if fm["id"] in seen:
            continue
        seen.add(fm["id"])
        type_node(fm)
        p = path_by_id.get(fm["id"])
        if not p:
            continue
        for verb, tid in parse_relations(p.read_text(encoding="utf-8")):
            g.add((AK[fm["id"]], AK[verb], AK[tid]))
            tgt = by_id.get(tid)
            if tgt:
                type_node(tgt)
                if tgt.get("perspective") == slice_perspective and tgt["id"] not in seen:
                    queue.append(tgt)
    return g


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-examples", action="store_true",
                    help="跳过 *EXAMPLE* 占位实体（门禁用；占位不代表真实业务）")
    ap.add_argument("--perspective", default=SLICE_PERSPECTIVE,
                    choices=["business", "product", "application", "data", "technical"],
                    help="校验视角（默认 data）")
    args = ap.parse_args(argv)

    shapes = Graph().parse(str(ONT_DIR / "shapes.ttl"), format="turtle")
    stored = shapes.value(AK.Ontology, AK.sourceHash)
    current = source_hash()
    if stored is None or str(stored) != current:
        print(f"[FAIL] stale: shapes sourceHash={stored} 当前={current}；先跑 generate")
        return 1
    # 解耦校验：按 --perspective 只保留该视角 NodeShape 的 targetClass
    persp_iri = AK[args.perspective.capitalize() + "Perspective"]
    for s in set(shapes.subjects(RDF.type, SH.NodeShape)):
        if shapes.value(s, AK.perspective) != persp_iri:
            for o in list(shapes.objects(s, SH.targetClass)):
                shapes.remove((s, SH.targetClass, o))
    entities = iter_entity_files()
    if args.skip_examples:
        entities = [(p, fm) for p, fm in entities if "EXAMPLE" not in p.as_posix()]
    data_graph = build_abox(entities, args.perspective)
    print(f"[INFO] 实体文件 {len(entities)} 个；{args.perspective} 子图三元组 {len(data_graph)}")

    conforms, _, report_text = shacl_validate(
        data_graph, shacl_graph=shapes, inference="none", abort_on_first=False
    )
    print(f"[{'PASS' if conforms else 'FAIL'}] pyshacl conforms={conforms}")
    if not conforms:
        print("\n".join(report_text.splitlines()[:60]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
