"""Unified query facade behavior and image-boundary regressions."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
for path in (str(SCRIPTS_DIR), str(REPO_ROOT / "agent/scripts/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from rdflib import Literal, URIRef  # noqa: E402
from rdflib.namespace import RDF, RDFS, XSD  # noqa: E402

from ontology.fts import build_fts  # noqa: E402
from ontology.graph import AK  # noqa: E402
from ontology.model import GraphIRI, Quad, Section, Source, Term, TermKind  # noqa: E402
from ontology.store import StrictStore  # noqa: E402


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _source(path: str, title_path: str, body: str, *, full_id=None, line_start=1) -> Source:
    file_hash = _hash(path + body)
    line_hash = _hash(body)
    source_hash = _hash(path + title_path + str(line_start) + body)
    return Source(
        source_id="src-" + source_hash[:32],
        path=path,
        title_path=title_path,
        line_start=line_start,
        line_end=line_start + max(1, len(body.splitlines())) - 1,
        file_hash=file_hash,
        line_hash=line_hash,
        source_hash=source_hash,
        full_id=full_id,
    )


def _section(path: str, title_path: str, body: str, *, full_id=None, line_start=1) -> Section:
    source = _source(path, title_path, body, full_id=full_id, line_start=line_start)
    return Section(
        path=source.path,
        title_path=source.title_path,
        line_start=source.line_start,
        line_end=source.line_end,
        body=body,
        file_hash=source.file_hash,
        line_hash=source.line_hash,
        source_hash=source.source_hash,
        source_id=source.source_id,
        full_id=source.full_id,
    )


def _term(value):
    if isinstance(value, Literal):
        return Term(TermKind.LITERAL, str(value), str(value.datatype) if value.datatype else None, value.language)
    return Term(TermKind.IRI, str(value))


def _quad(subject, predicate, obj, source: Source, *, graph=GraphIRI.ASSERTED, origin="asserted") -> Quad:
    return Quad(graph, _term(subject), _term(predicate), _term(obj), (source,), origin=origin)


def create_query_database(root: Path) -> Path:
    """Create a real strict SQLite fixture with identities, edges, cycles and FTS rows."""
    docs = root / "docs"
    db_path = docs / ".knowledge-index" / "knowledge.sqlite3"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-A.md",
            "API A",
            "接口needle 正文。\n",
            full_id="APP-A/MS-A/API-A",
        ),
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-A/关系.md",
            "API A / 关系",
            "A 与 B 的显式关系。\n",
            full_id="APP-A/MS-A/API-A",
            line_start=20,
        ),
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-B.md",
            "API B",
            "B body\n",
            full_id="APP-A/MS-A/API-B",
        ),
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-C.md",
            "API C",
            "C body\n",
            full_id="APP-A/MS-A/API-C",
        ),
        _section(
            "docs/knowledge/application/APP-B/MS-B/DUP-X.md",
            "DUP B",
            "duplicate one\n",
            full_id="APP-B/MS-B/DUP-X",
        ),
        _section(
            "docs/knowledge/application/APP-C/MS-C/DUP-X.md",
            "DUP C",
            "duplicate two\n",
            full_id="APP-C/MS-C/DUP-X",
        ),
        _section("README.md", "README", "forbiddenneedle must stay out.\n"),
    ]
    section_by_path = {section.path: section for section in sections}
    a = section_by_path["docs/knowledge/application/APP-A/MS-A/API-A.md"]
    b = section_by_path["docs/knowledge/application/APP-A/MS-A/API-B.md"]
    c = section_by_path["docs/knowledge/application/APP-A/MS-A/API-C.md"]
    dup_b = section_by_path["docs/knowledge/application/APP-B/MS-B/DUP-X.md"]
    dup_c = section_by_path["docs/knowledge/application/APP-C/MS-C/DUP-X.md"]

    entities = (
        ("urn:ai-knowledge:entity:node-a", "APP-A/MS-A/API-A", "API-A", "API Endpoint", a),
        ("urn:ai-knowledge:entity:node-b", "APP-A/MS-A/API-B", "API-B", "API Endpoint", b),
        ("urn:ai-knowledge:entity:node-c", "APP-A/MS-A/API-C", "API-C", "API Endpoint", c),
        ("urn:ai-knowledge:entity:node-dup-b", "APP-B/MS-B/DUP-X", "DUP-X", "API Endpoint", dup_b),
        ("urn:ai-knowledge:entity:node-dup-c", "APP-C/MS-C/DUP-X", "DUP-X", "API Endpoint", dup_c),
    )
    quads = []
    for node_key, full_id, local_id, _type, section in entities:
        node = URIRef(node_key)
        source = section.as_source()
        quads.extend([
            _quad(node, RDF.type, AK.Entity, source),
            _quad(node, RDF.type, AK.API, source),
            _quad(node, AK.id, Literal(local_id), source),
            _quad(node, AK.fullId, Literal(full_id), source),
            _quad(node, AK.type, Literal(_type), source),
            _quad(node, AK.title, Literal(full_id.rsplit("/", 1)[-1]), source),
            _quad(node, AK.description, Literal(full_id + " description"), source),
            _quad(node, AK.timestamp, Literal("2026-12-11T00:00:00Z", datatype=XSD.dateTime), source),
        ])
    quads.extend([
        _quad(URIRef("urn:ai-knowledge:entity:node-a"), AK.implements_to, URIRef("urn:ai-knowledge:entity:node-b"), a.as_source()),
        _quad(URIRef("urn:ai-knowledge:entity:node-b"), AK.implements_to, URIRef("urn:ai-knowledge:entity:node-a"), b.as_source()),
        _quad(URIRef("urn:ai-knowledge:entity:node-b"), AK.implements_to, URIRef("urn:ai-knowledge:entity:node-c"), b.as_source()),
    ])

    store = StrictStore(db_path)
    try:
        store.initialize()
        for section in sections:
            store.add_section(section)
        for quad in quads:
            store.add_quad(quad)
        build_fts(store.connection, sections)
        store.set_meta("build_status", "PASS")
        store.set_meta("fts_status", "PASS")
    finally:
        store.close()
    return db_path


def query_config(root: Path, db_path: Path, *, compatibility_mode: bool = True) -> dict:
    return {
        "repo_root": root,
        "doc_root": root / "docs",
        "knowledge_root": root / "docs" / "knowledge",
        "schema_path": REPO_ROOT / "agent/semantics/ontology/schema.json",
        "db_path": db_path,
        "compatibility_mode": compatibility_mode,
    }


class QueryFacadeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "knowledge").mkdir(parents=True)
        self.db_path = create_query_database(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_entity_accepts_iri_full_id_and_legacy_id(self):
        from ontology.query import entity

        config = query_config(self.root, self.db_path)
        by_iri = entity(config, "urn:ai-knowledge:entity:node-a")
        by_full_id = entity(config, "APP-A/MS-A/API-A")
        by_legacy = entity(config, "API-A")

        self.assertEqual(by_iri.status, "PASS")
        self.assertEqual(by_iri.results[0]["full_id"], "APP-A/MS-A/API-A")
        self.assertEqual(by_full_id.results[0]["node_key"], "urn:ai-knowledge:entity:node-a")
        self.assertEqual(by_legacy.results[0]["node_key"], "urn:ai-knowledge:entity:node-a")

        strict = entity(query_config(self.root, self.db_path, compatibility_mode=False), "API-A")
        self.assertEqual(strict.status, "NOT_FOUND")

    def test_duplicate_identity_returns_ambiguous(self):
        from ontology.query import entity

        result = entity(query_config(self.root, self.db_path), "DUP-X")

        self.assertEqual(result.status, "AMBIGUOUS")
        self.assertEqual(len(result.results), 2)
        self.assertEqual([item["full_id"] for item in result.results], ["APP-B/MS-B/DUP-X", "APP-C/MS-C/DUP-X"])

    def test_neighbors_depth_and_direction_limits(self):
        from ontology.query import neighbors

        config = query_config(self.root, self.db_path)
        outgoing = neighbors(config, "APP-A/MS-A/API-A", depth=2, direction="out")
        incoming = neighbors(config, "APP-A/MS-A/API-B", depth=1, direction="in")
        both = neighbors(config, "APP-A/MS-A/API-A", depth=3, direction="both")

        self.assertEqual(outgoing.status, "PASS")
        self.assertEqual({node["full_id"] for node in outgoing.nodes}, {"APP-A/MS-A/API-A", "APP-A/MS-A/API-B", "APP-A/MS-A/API-C"})
        self.assertEqual({node["full_id"] for node in incoming.nodes}, {"APP-A/MS-A/API-A", "APP-A/MS-A/API-B"})
        keys = [node["node_key"] for node in both.nodes]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len({edge["key"] for edge in both.edges}), len(both.edges))

        for depth in (0, 4):
            with self.subTest(depth=depth), self.assertRaises(ValueError):
                neighbors(config, "APP-A/MS-A/API-A", depth=depth)
        with self.assertRaises(ValueError):
            neighbors(config, "APP-A/MS-A/API-A", direction="side")

    def test_path_is_forward_explicit_and_cycle_safe(self):
        from ontology.query import path

        config = query_config(self.root, self.db_path)
        forward = path(config, "APP-A/MS-A/API-A", "APP-A/MS-A/API-C", max_depth=2)
        reverse = path(config, "APP-A/MS-A/API-C", "APP-A/MS-A/API-A", max_depth=3)

        self.assertEqual(forward.status, "PASS")
        self.assertEqual(forward.path, ["APP-A/MS-A/API-A", "APP-A/MS-A/API-B", "APP-A/MS-A/API-C"])
        self.assertEqual(len(forward.nodes), len({node["node_key"] for node in forward.nodes}))
        self.assertEqual(reverse.status, "NOT_FOUND")
        with self.assertRaises(ValueError):
            path(config, "APP-A/MS-A/API-A", "APP-A/MS-A/API-C", max_depth=4)

    def test_search_rejects_non_positive_limits(self):
        from ontology.query import search

        config = query_config(self.root, self.db_path)
        for limit in (0, -1):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                search(config, "接口needle", limit=limit)

    def test_stats_queries_sqlite_without_loading_rdf_dataset(self):
        from unittest import mock
        from ontology.query import stats

        with mock.patch("ontology.query._load_dataset", side_effect=AssertionError("stats must not load quads")):
            result = stats(query_config(self.root, self.db_path))

        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.results[0]["documents"], 7)
        self.assertEqual(result.results[0]["sections"], 7)
        self.assertEqual(result.results[0]["entities"], 5)
        store = StrictStore(self.db_path)
        try:
            expected_edges = store.connection.execute("SELECT COUNT(*) FROM quads WHERE graph_id=2").fetchone()[0]
        finally:
            store.close()
        self.assertEqual(result.results[0]["edges"]["asserted"], expected_edges)

    def test_search_uses_only_whitelisted_sections(self):
        from ontology.query import search

        config = query_config(self.root, self.db_path)
        hit = search(config, "接口needle")
        forbidden = search(config, "forbiddenneedle")

        self.assertEqual(hit.status, "PASS")
        self.assertEqual([item["path"] for item in hit.results], ["docs/knowledge/application/APP-A/MS-A/API-A.md"])
        self.assertIn("接口", hit.results[0]["snippet"])
        self.assertEqual(forbidden.results, [])


    def test_entity_and_search_trust_carry_trust_v2_fields(self):
        from ontology.query import entity, search

        config = query_config(self.root, self.db_path)
        config["now"] = "2026-12-11T00:00:00+00:00"

        item = entity(config, "APP-A/MS-A/API-A").results[0]
        trust = item["trust"]
        for key in ("score", "label", "basis", "formula", "official_trust_tier"):
            self.assertIn(key, trust)
        self.assertEqual(trust["formula"], "ai-knowledge/trust-v2")
        self.assertEqual(trust["official_trust_tier"], "unverified")
        self.assertIsInstance(trust["score"], int)
        self.assertIn(trust["label"], {"low", "medium", "high"})
        self.assertEqual(set(trust["basis"]), {"identity", "relations", "references", "freshness"})
        self.assertEqual(trust["status"], "PASS")

        hits = search(config, "接口needle").results
        self.assertTrue(hits)
        hit_trust = hits[0]["trust"]
        self.assertEqual(hit_trust["formula"], "ai-knowledge/trust-v2")
        self.assertEqual(set(hit_trust["basis"]), {"identity", "relations", "references", "freshness"})

    def test_unresolved_status_comes_from_the_machine_schema(self):
        from ontology.query import _unresolved_host_status

        schema = json.loads((REPO_ROOT / "agent/semantics/ontology/schema.json").read_text(encoding="utf-8"))
        config = query_config(self.root, self.db_path)
        self.assertEqual(_unresolved_host_status(config), schema["identity"]["unresolved_host_status"])

        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads((REPO_ROOT / "agent/semantics/ontology/schema.json").read_text(encoding="utf-8"))
            data["identity"]["unresolved_host_status"] = "FAIL"
            path = Path(tmp) / "schema.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_unresolved_host_status({**config, "schema_path": path}), "FAIL")


BEHAVIOR_NODE = URIRef("https://ai-knowledge.local/ontology#behavior/submit")
SETTLE_NODE = URIRef("https://ai-knowledge.local/ontology#behavior/settle")


def create_behavior_database(root: Path) -> Path:
    """Create a strict SQLite fixture with one entity and one TBox behavior."""
    docs = root / "docs"
    db_path = docs / ".knowledge-index" / "knowledge.sqlite3"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-A.md",
            "API A",
            "接口needle 正文。\n",
            full_id="APP-A/MS-A/API-A",
        ),
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-Z.md",
            "API Z",
            "Z body\n",
            full_id="APP-A/MS-A/API-Z",
        ),
        _section(
            "docs/knowledge/application/APP-A/MS-A/BILL-1.md",
            "BILL 1",
            "收费单 body\n",
            full_id="APP-A/MS-A/BILL-1",
        ),
    ]
    a = sections[0]
    bill = sections[2]
    node = URIRef("urn:ai-knowledge:entity:node-a")
    bill_node = URIRef("urn:ai-knowledge:entity:node-bill")
    source = a.as_source()
    bill_source = bill.as_source()
    quads = [
        _quad(node, RDF.type, AK.Entity, source),
        _quad(node, RDF.type, AK.API, source),
        _quad(node, AK.id, Literal("API-A"), source),
        _quad(node, AK.fullId, Literal("APP-A/MS-A/API-A"), source),
        _quad(node, AK.type, Literal("API Endpoint"), source),
        _quad(node, AK.title, Literal("API-A"), source),
        _quad(node, AK.description, Literal("API-A description"), source),
        _quad(node, AK.timestamp, Literal("2026-12-11T00:00:00Z", datatype=XSD.dateTime), source),
        _quad(BEHAVIOR_NODE, RDF.type, AK.Behavior, source, graph=GraphIRI.ONTOLOGY),
        _quad(BEHAVIOR_NODE, AK.behaviorId, Literal("submit"), source, graph=GraphIRI.ONTOLOGY),
        _quad(BEHAVIOR_NODE, AK.ownerClass, AK.API, source, graph=GraphIRI.ONTOLOGY),
        _quad(BEHAVIOR_NODE, AK.kind, Literal("action"), source, graph=GraphIRI.ONTOLOGY),
        _quad(BEHAVIOR_NODE, RDFS.label, Literal("提交收费单"), source, graph=GraphIRI.ONTOLOGY),
        _quad(bill_node, RDF.type, AK.Entity, bill_source),
        _quad(bill_node, AK.id, Literal("BILL-1"), bill_source),
        _quad(bill_node, AK.fullId, Literal("APP-A/MS-A/BILL-1"), bill_source),
        _quad(bill_node, AK.type, Literal("ChargeBill"), bill_source),
        _quad(bill_node, AK.title, Literal("BILL-1"), bill_source),
        _quad(bill_node, AK.description, Literal("BILL-1 description"), bill_source),
        _quad(bill_node, AK.timestamp, Literal("2026-12-11T00:00:00Z", datatype=XSD.dateTime), bill_source),
        _quad(SETTLE_NODE, RDF.type, AK.Behavior, bill_source, graph=GraphIRI.ONTOLOGY),
        _quad(SETTLE_NODE, AK.behaviorId, Literal("settle"), bill_source, graph=GraphIRI.ONTOLOGY),
        _quad(SETTLE_NODE, AK.ownerClass, AK.ChargeBill, bill_source, graph=GraphIRI.ONTOLOGY),
        _quad(SETTLE_NODE, AK.kind, Literal("action"), bill_source, graph=GraphIRI.ONTOLOGY),
        _quad(SETTLE_NODE, RDFS.label, Literal("结算收费单"), bill_source, graph=GraphIRI.ONTOLOGY),
    ]

    store = StrictStore(db_path)
    try:
        store.initialize()
        for section in sections:
            store.add_section(section)
        for quad in quads:
            store.add_quad(quad)
        build_fts(store.connection, sections)
        store.set_meta("build_status", "PASS")
        store.set_meta("fts_status", "PASS")
    finally:
        store.close()
    return db_path


class BehaviorAssociationTests(unittest.TestCase):
    """entity 查询按 owner_class 关联 behavior；索引无公理三元组时 axioms 仍是稳定空数组。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "knowledge").mkdir(parents=True)
        self.db_path = create_behavior_database(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_entity_returns_behaviors_and_axioms_keys(self):
        from ontology.query import entity

        config = query_config(self.root, self.db_path)
        item = entity(config, "APP-A/MS-A/API-A").results[0]

        self.assertIn("behaviors", item)
        self.assertIn("axioms", item)
        self.assertEqual(item["axioms"], [])
        self.assertEqual([item["behavior_id"] for item in item["behaviors"]], ["submit"])
        self.assertEqual(item["behaviors"][0]["owner_class"], "API")
        self.assertEqual(item["behaviors"][0]["kind"], "action")
        self.assertEqual(item["behaviors"][0]["label"], "提交收费单")
        self.assertEqual(item["behaviors"][0]["graph"], "ontology")
        self.assertEqual(item["relations"], [])

    def test_domain_style_entity_associates_through_declared_type(self):
        from ontology.query import entity

        config = query_config(self.root, self.db_path)
        item = entity(config, "APP-A/MS-A/BILL-1").results[0]

        self.assertEqual([ref["behavior_id"] for ref in item["behaviors"]], ["settle"])
        self.assertEqual(item["behaviors"][0]["owner_class"], "ChargeBill")
        self.assertEqual(item["axioms"], [])

    def test_behaviors_for_matches_owner_class_only(self):
        from ontology.query import behaviors_for, load_dataset

        dataset = load_dataset(query_config(self.root, self.db_path))
        self.assertEqual([ref.behavior_id for ref in behaviors_for("API", dataset)], ["submit"])
        self.assertEqual(behaviors_for("ENT", dataset), ())

    def test_unresolved_entity_keeps_stable_keys(self):
        from ontology.query import entity

        config = query_config(self.root, self.db_path)
        item = entity(config, "APP-A/MS-A/API-Z").results[0]

        self.assertEqual(item["behaviors"], [])
        self.assertEqual(item["axioms"], [])



AXIOM_NODE = URIRef("https://ai-knowledge.local/ontology#axiom/api-disjoint-ms")
AXIOM_NODE_DERIVED = URIRef("https://ai-knowledge.local/ontology#axiom/ent-subclass-api")
AXIOM_NODE_UNRELATED = URIRef("https://ai-knowledge.local/ontology#axiom/ent-disjoint-ds")


def _axiom_quads(node: URIRef, *, axiom_id: str, kind: str, subject, obj, scope: str,
                 source_text: str, rule_id: str, derived: bool, source: Source):
    return [
        _quad(node, RDF.type, AK.Axiom, source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.axiomId, Literal(axiom_id), source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.kind, Literal(kind), source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.subject, subject, source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.object, obj, source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.scope, Literal(scope), source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.source, Literal(source_text), source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.ruleId, Literal(rule_id), source, graph=GraphIRI.ONTOLOGY),
        _quad(node, AK.derived, Literal(derived), source, graph=GraphIRI.ONTOLOGY),
    ]


def create_axiom_database(root: Path) -> Path:
    """Create a strict SQLite fixture with TBox axiom declarations."""
    docs = root / "docs"
    db_path = docs / ".knowledge-index" / "knowledge.sqlite3"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        _section(
            "docs/knowledge/application/APP-A/MS-A/API-A.md",
            "API A",
            "接口needle 正文。\n",
            full_id="APP-A/MS-A/API-A",
        ),
        _section(
            "docs/knowledge/application/APP-A/MS-A/BILL-1.md",
            "BILL 1",
            "收费单 body\n",
            full_id="APP-A/MS-A/BILL-1",
        ),
    ]
    api_section, bill_section = sections
    node = URIRef("urn:ai-knowledge:entity:node-a")
    bill_node = URIRef("urn:ai-knowledge:entity:node-bill")
    api_source = api_section.as_source()
    bill_source = bill_section.as_source()
    quads = [
        _quad(node, RDF.type, AK.Entity, api_source),
        _quad(node, RDF.type, AK.API, api_source),
        _quad(node, AK.id, Literal("API-A"), api_source),
        _quad(node, AK.fullId, Literal("APP-A/MS-A/API-A"), api_source),
        _quad(node, AK.type, Literal("API Endpoint"), api_source),
        _quad(node, AK.title, Literal("API-A"), api_source),
        _quad(node, AK.description, Literal("API-A description"), api_source),
        _quad(node, AK.timestamp, Literal("2026-12-11T00:00:00Z", datatype=XSD.dateTime), api_source),
        _quad(bill_node, RDF.type, AK.Entity, bill_source),
        _quad(bill_node, AK.id, Literal("BILL-1"), bill_source),
        _quad(bill_node, AK.fullId, Literal("APP-A/MS-A/BILL-1"), bill_source),
        _quad(bill_node, AK.type, Literal("ChargeBill"), bill_source),
        _quad(bill_node, AK.title, Literal("BILL-1"), bill_source),
        _quad(bill_node, AK.description, Literal("BILL-1 description"), bill_source),
        _quad(bill_node, AK.timestamp, Literal("2026-12-11T00:00:00Z", datatype=XSD.dateTime), bill_source),
    ]
    quads.extend(_axiom_quads(
        AXIOM_NODE,
        axiom_id="api-disjoint-ms",
        kind="disjointWith",
        subject=AK.API,
        obj=AK.MS,
        scope="meta",
        source_text="meta-schema",
        rule_id="meta.axiom.api-disjoint-ms",
        derived=False,
        source=api_source,
    ))
    quads.extend(_axiom_quads(
        AXIOM_NODE_DERIVED,
        axiom_id="ent-subclass-api",
        kind="subClassOf",
        subject=AK.ENT,
        obj=AK.API,
        scope="meta",
        source_text="classes.types",
        rule_id="derive.classes.levels.subClassOf",
        derived=True,
        source=api_source,
    ))
    quads.extend(_axiom_quads(
        AXIOM_NODE_UNRELATED,
        axiom_id="ent-disjoint-ds",
        kind="disjointWith",
        subject=AK.ENT,
        obj=AK.DS,
        scope="meta",
        source_text="meta-schema",
        rule_id="meta.axiom.ent-disjoint-ds",
        derived=False,
        source=bill_source,
    ))

    store = StrictStore(db_path)
    try:
        store.initialize()
        for section in sections:
            store.add_section(section)
        for quad in quads:
            store.add_quad(quad)
        build_fts(store.connection, sections)
        store.set_meta("build_status", "PASS")
        store.set_meta("fts_status", "PASS")
    finally:
        store.close()
    return db_path


class AxiomAssociationTests(unittest.TestCase):
    """entity 查询按 subject/object 类关联 TBox 公理。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "knowledge").mkdir(parents=True)
        self.db_path = create_axiom_database(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_entity_returns_axioms_associated_by_class(self):
        from ontology.query import entity

        config = query_config(self.root, self.db_path)
        item = entity(config, "APP-A/MS-A/API-A").results[0]

        self.assertEqual(
            [axiom["axiom_id"] for axiom in item["axioms"]],
            ["api-disjoint-ms", "ent-subclass-api"],
        )
        explicit = item["axioms"][0]
        self.assertEqual(explicit["kind"], "disjointWith")
        self.assertEqual(explicit["subject"], "API")
        self.assertEqual(explicit["object"], "MS")
        self.assertEqual(explicit["scope"], "meta")
        self.assertEqual(explicit["source"], "meta-schema")
        self.assertEqual(explicit["rule_id"], "meta.axiom.api-disjoint-ms")
        self.assertIs(explicit["derived"], False)
        self.assertEqual(explicit["graph"], "ontology")
        self.assertEqual(explicit["matched_as"], "subject")

        derived = item["axioms"][1]
        self.assertEqual(derived["kind"], "subClassOf")
        self.assertIs(derived["derived"], True)
        self.assertEqual(derived["matched_as"], "object")

    def test_axioms_for_matches_subject_and_object_terms(self):
        from ontology.query import axioms_for, load_dataset

        dataset = load_dataset(query_config(self.root, self.db_path))
        self.assertEqual(
            [ref.axiom_id for ref in axioms_for("API", dataset)],
            ["api-disjoint-ms", "ent-subclass-api"],
        )
        self.assertEqual(
            [ref.axiom_id for ref in axioms_for("ENT", dataset)],
            ["ent-disjoint-ds", "ent-subclass-api"],
        )
        self.assertEqual(axioms_for("TBL", dataset), ())

    def test_entity_without_matching_axioms_returns_empty_list(self):
        from ontology.query import entity

        config = query_config(self.root, self.db_path)
        item = entity(config, "APP-A/MS-A/BILL-1").results[0]

        self.assertEqual(item["axioms"], [])


if __name__ == "__main__":
    unittest.main()
