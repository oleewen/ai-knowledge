"""OWL-RL inference and provenance contracts."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR), str(REPO_ROOT / "agent/dev/tooling/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.inference import (
    InferenceError,
    check_closure_consistency,
    minimize_premises,
    run_owlrl,
)
from ontology.graph import build_graph_bundle
from ontology.model import Source
from ontology.pipeline import build_database, validate_direct
from ontology.schema import (
    axiom_triples,
    derive_axioms,
    load_schema,
    validate_axioms,
)

AK = Namespace("https://ai-knowledge.local/ontology#")
V2_SCHEMA_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"


def source(source_id: str, path: str = "knowledge/a.md") -> Source:
    return Source(
        source_id=source_id,
        path=path,
        title_path="A",
        line_start=1,
        line_end=1,
        file_hash="a" * 64,
        line_hash="b" * 64,
        source_hash="c" * 64,
        id="A",
    )


class InferenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ontology = Graph()
        self.asserted = Graph()
        self.A = AK.A
        self.B = AK.B
        self.x = AK.x
        self.ontology.add((self.A, RDFS.subClassOf, self.B))
        self.asserted.add((self.x, RDF.type, self.A))
        self.sources = {
            (self.A, RDFS.subClassOf, self.B): (source("src-schema", "schema.json"),),
            (self.x, RDF.type, self.A): (source("src-body"),),
        }

    def test_shacl_runs_before_owlrl(self):
        calls = []

        def shacl(*args, **kwargs):
            calls.append("shacl")
            from ontology.status import ValidationReport, ValidationStatus
            return ValidationReport(ValidationStatus.PASS, ("SHACL OK",))

        def owl(*args, **kwargs):
            calls.append("owlrl")
            from ontology.inference import InferredResult
            from ontology.status import ValidationStatus
            return InferredResult(ValidationStatus.PASS, Graph(), ())

        with mock.patch("ontology.pipeline.run_shacl", side_effect=shacl), \
             mock.patch("ontology.pipeline.run_owlrl", side_effect=owl), \
             mock.patch("ontology.pipeline._load_direct_bundle") as load:
            from ontology.schema import load_schema
            bundle = mock.Mock(
                report=mock.Mock(status=__import__("ontology.status", fromlist=["ValidationStatus"]).ValidationStatus.PASS, messages=()),
                ontology=Graph(),
                asserted=Graph(),
                inferred=Graph(),
                sources=(),
                source_map={},
                entities={"x": {}},
                shapes=Graph(),
            )
            load.return_value = (bundle, load_schema(V2_SCHEMA_PATH))
            result = validate_direct({"repo_root": Path(tempfile.gettempdir())})
        self.assertEqual(calls, ["shacl", "owlrl"])
        self.assertEqual(result.status.value, "PASS")

    def test_subclass_inference_has_minimal_premises(self):
        result = run_owlrl(self.ontology, self.asserted, source_map=self.sources, build_id="build-1")
        triple = (self.x, RDF.type, self.B)
        self.assertIn(triple, result.graph)
        record = next(item for item in result.provenance if item.triple == triple)
        self.assertEqual(
            {(self.A, RDFS.subClassOf, self.B), (self.x, RDF.type, self.A)},
            set(record.premises),
        )
        self.assertEqual(record.origin, "inferred")
        self.assertEqual(record.build_id, "build-1")

    def test_inferred_provenance_unions_sources(self):
        result = run_owlrl(self.ontology, self.asserted, source_map=self.sources)
        record = next(item for item in result.provenance if item.triple == (self.x, RDF.type, self.B))
        self.assertEqual({s.source_id for s in record.sources}, {"src-schema", "src-body"})

    def test_inference_without_asserted_premise_fails(self):
        with self.assertRaises(InferenceError):
            minimize_premises((self.x, RDF.type, self.B), Graph(), Graph())
        result = run_owlrl(Graph(), Graph(), source_map={})
        self.assertEqual(result.status.value, "FAIL")
        no_source = run_owlrl(self.ontology, self.asserted, source_map={})
        self.assertEqual(no_source.status.value, "FAIL")
        self.assertIn("source", "\n".join(no_source.messages))

    def test_closure_recheck_detects_missing_inferred_edge(self):
        result = run_owlrl(self.ontology, self.asserted, source_map=self.sources)
        result.graph.remove((self.x, RDF.type, self.B))
        report = check_closure_consistency(self.ontology, self.asserted, result.graph)
        self.assertEqual(report.status.value, "FAIL")

    def test_inverse_domain_range_and_subproperty_inference_are_real(self):
        ontology = Graph()
        asserted = Graph()
        p = URIRef("https://example.test/p")
        q = URIRef("https://example.test/q")
        r = URIRef("https://example.test/r")
        C = URIRef("https://example.test/C")
        D = URIRef("https://example.test/D")
        x = URIRef("https://example.test/x")
        y = URIRef("https://example.test/y")
        ontology.add((p, OWL.inverseOf, q))
        ontology.add((p, RDFS.domain, C))
        ontology.add((p, RDFS.range, D))
        ontology.add((p, RDFS.subPropertyOf, r))
        asserted.add((x, RDF.type, AK.Entity))
        asserted.add((y, RDF.type, AK.Entity))
        asserted.add((x, p, y))
        source_map = {
            (p, OWL.inverseOf, q): (source("src-inverse"),),
            (p, RDFS.domain, C): (source("src-domain"),),
            (p, RDFS.range, D): (source("src-range"),),
            (p, RDFS.subPropertyOf, r): (source("src-subproperty"),),
            (x, RDF.type, AK.Entity): (source("src-x"),),
            (y, RDF.type, AK.Entity): (source("src-y"),),
            (x, p, y): (source("src-edge"),),
        }
        result = run_owlrl(ontology, asserted, source_map=source_map, build_id="build-property")
        self.assertEqual(result.status.value, "PASS")
        self.assertIn((y, q, x), result.graph)
        self.assertIn((x, RDF.type, C), result.graph)
        self.assertIn((y, RDF.type, D), result.graph)
        self.assertIn((x, r, y), result.graph)
        self.assertTrue(result.provenance)
    def test_non_subclass_rules_have_minimal_premises_and_closure_recheck(self):
        ontology = Graph()
        asserted = Graph()
        p = URIRef("https://example.test/p")
        q = URIRef("https://example.test/q")
        r = URIRef("https://example.test/r")
        C = URIRef("https://example.test/C")
        D = URIRef("https://example.test/D")
        x = URIRef("https://example.test/x")
        y = URIRef("https://example.test/y")
        ontology.add((p, OWL.inverseOf, q))
        ontology.add((p, RDFS.domain, C))
        ontology.add((p, RDFS.range, D))
        ontology.add((p, RDFS.subPropertyOf, r))
        asserted.add((x, RDF.type, AK.Entity))
        asserted.add((y, RDF.type, AK.Entity))
        asserted.add((x, p, y))
        source_map = {
            triple: (source("src-" + str(index)),)
            for index, triple in enumerate(tuple(ontology) + tuple(asserted))
        }
        result = run_owlrl(ontology, asserted, source_map=source_map, build_id="build-rules")
        self.assertEqual(result.status.value, "PASS")
        expected = {
            (x, RDF.type, C): ("rdfs:domain", (p, RDFS.domain, C)),
            (y, RDF.type, D): ("rdfs:range", (p, RDFS.range, D)),
            (y, q, x): ("owl:inverseOf", (p, OWL.inverseOf, q)),
            (x, r, y): ("rdfs:subPropertyOf", (p, RDFS.subPropertyOf, r)),
        }
        edge = (x, p, y)
        for target, (rule_id, axiom) in expected.items():
            record = next(item for item in result.provenance if item.triple == target)
            self.assertEqual(record.rule_id, rule_id)
            self.assertEqual(set(record.premises), {axiom, edge})
            missing = Graph()
            for triple in result.graph:
                missing.add(triple)
            missing.remove(target)
            report = check_closure_consistency(ontology, asserted, missing)
            self.assertEqual(report.status.value, "FAIL")
            self.assertTrue(any("closure.missing" in message for message in report.messages))



    def test_inferred_provenance_persists_with_rebuildable_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            doc_root = root / "company"
            (doc_root / "knowledge").mkdir(parents=True)
            entity_path = doc_root / "knowledge" / "VC-A" / "VC-A.md"
            entity_path.parent.mkdir(parents=True)
            entity_path.write_text(
                "---\nontology:\n  version: 1\n  id: VC-A\n  type: Value Chain\n"
                "  title: A\n  description: A\n  tags: [business]\n"
                "  timestamp: \"2026-12-10T00:00:00+08:00\"\n  hierarchy: VC\n---\n# A\n",
                encoding="utf-8",
            )
            config = {"repo_root": root, "doc_root": doc_root, "knowledge_root": doc_root / "knowledge"}
            schema = load_schema(V2_SCHEMA_PATH)
            bundle = build_graph_bundle(config, schema)
            A = AK.A
            B = AK.B
            x = URIRef("https://example.test/x")
            bundle.meta.add((A, RDFS.subClassOf, B))
            bundle.asserted.add((x, RDF.type, A))
            schema_source = source("src-schema", "schema.json")
            body_source = source("src-body", "knowledge/a.md")
            bundle.source_map[(A, RDFS.subClassOf, B)] = (schema_source,)
            bundle.source_map[(x, RDF.type, A)] = (body_source,)
            inferred = run_owlrl(bundle.ontology, bundle.asserted, source_map=bundle.source_map, build_id="build-persist")
            from ontology.pipeline import persist_build
            result = persist_build(config, bundle, schema, inferred, "build-persist")
            self.assertEqual(result.status.value, "PASS")
            import sqlite3
            connection = sqlite3.connect(result.db_path)
            try:
                rules = connection.execute("SELECT rule_id, build_id, origin FROM inference_rules").fetchall()
                premise_count = connection.execute("SELECT COUNT(*) FROM inference_premises").fetchone()[0]
                source_count = connection.execute("SELECT COUNT(*) FROM quad_sources WHERE quad_id IN (SELECT inferred_quad_id FROM inference_rules)").fetchone()[0]
            finally:
                connection.close()
            self.assertEqual(rules, [("rdfs:subClassOf", "build-persist", "inferred")])
            self.assertEqual(premise_count, 2)
            self.assertGreaterEqual(source_count, 2)

    def test_schema_hash_change_forces_full_rebuild(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        doc_root = root / "company"
        (doc_root / "knowledge").mkdir(parents=True)
        (doc_root / "knowledge" / "a.md").write_text(
            "---\nontology:\n  version: 1\n  id: VC-A\n  type: Value Chain\n"
            "  title: A\n  description: A\n  tags: [business]\n"
            "  timestamp: 2026-12-10T00:00:00+08:00\n  hierarchy: VC\n---\n# A\n",
            encoding="utf-8",
        )
        schema_path = root / "schema.json"
        schema_path.write_bytes(V2_SCHEMA_PATH.read_bytes())
        (root / "schema.schema.json").write_bytes((REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.schema.json").read_bytes())
        config = {
            "repo_root": root,
            "doc_root": doc_root,
            "knowledge_root": doc_root / "knowledge",
            "schema_path": schema_path,
        }
        first = build_database(config)
        self.assertEqual(first.status.value, "PASS")
        data = __import__("json").loads(schema_path.read_text(encoding="utf-8"))
        data["build"]["generator_version"] = "changed"
        schema_path.write_text(__import__("json").dumps(data, ensure_ascii=False), encoding="utf-8")
        second = build_database(config)
        self.assertEqual(second.status.value, "PASS")
        self.assertNotEqual(first.schema_hash, second.schema_hash)



EXPLICIT_AXIOMS = {
    "tbl-subclass-ent": {
        "kind": "subClassOf",
        "subject": "TBL",
        "object": "ENT",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.tbl-subclass-ent",
    },
    "depends-subproperty-uses": {
        "kind": "subPropertyOf",
        "subject": "depends_to",
        "object": "uses_to",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.depends-subproperty-uses",
    },
    "parent-inverse-used-by": {
        "kind": "inverseOf",
        "subject": "parent",
        "object": "used_by",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.parent-inverse-used-by",
    },
    "uses-domain-ent": {
        "kind": "domain",
        "subject": "uses_to",
        "object": "ENT",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.uses-domain-ent",
    },
    "uses-range-ds": {
        "kind": "range",
        "subject": "uses_to",
        "object": "DS",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.uses-range-ds",
    },
    "ent-disjoint-ds": {
        "kind": "disjointWith",
        "subject": "ENT",
        "object": "DS",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.ent-disjoint-ds",
    },
    "tbl-equivalent-ent": {
        "kind": "equivalentClass",
        "subject": "TBL",
        "object": "ENT",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.tbl-equivalent-ent",
    },
    "depends-equivalent-uses": {
        "kind": "equivalentProperty",
        "subject": "depends_to",
        "object": "uses_to",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.depends-equivalent-uses",
    },
}
EXPECTED_EXPLICIT_TRIPLES = (
    (AK.TBL, RDFS.subClassOf, AK.ENT),
    (AK.depends_to, RDFS.subPropertyOf, AK.uses_to),
    (AK.parent, OWL.inverseOf, AK.used_by),
    (AK.uses_to, RDFS.domain, AK.ENT),
    (AK.uses_to, RDFS.range, AK.DS),
    (AK.ENT, OWL.disjointWith, AK.DS),
    (AK.TBL, OWL.equivalentClass, AK.ENT),
    (AK.depends_to, OWL.equivalentProperty, AK.uses_to),
)
EXPECTED_DERIVED_TRIPLES = (
    (AK.parent, OWL.inverseOf, AK.children),
    (AK.settles_to, RDFS.domain, AK.ChargeBill),
    (AK.settles_to, RDFS.range, AK.Settlement),
    (AK["BSD-L1"], RDFS.subClassOf, AK.BSD),
)
EXPLICIT_ONLY_KINDS = ("disjointWith", "equivalentClass", "equivalentProperty")


def v2_schema_data(mutate=None) -> dict:
    data = json.loads(V2_SCHEMA_PATH.read_text(encoding="utf-8"))
    if mutate is not None:
        mutate(data)
    return data


class AxiomBridgeTests(unittest.TestCase):
    """公理层：派生、显式校验与 owl:inverseOf 桥接。"""

    def test_all_eight_kinds_project_expected_triples(self):
        data = v2_schema_data(lambda schema: schema.__setitem__("axioms", json.loads(json.dumps(EXPLICIT_AXIOMS))))
        validate_axioms(data)
        triples = set(axiom_triples(data))

        for expected in EXPECTED_EXPLICIT_TRIPLES + EXPECTED_DERIVED_TRIPLES:
            with self.subTest(triple=str(expected)):
                self.assertIn(expected, triples)

        node = URIRef(f"{AK}axiom/ent-disjoint-ds")
        self.assertIn((node, RDF.type, AK.Axiom), triples)
        self.assertIn((node, AK.axiomId, Literal("ent-disjoint-ds")), triples)
        self.assertIn((node, AK.kind, Literal("disjointWith")), triples)
        self.assertIn((node, AK.subject, AK.ENT), triples)
        self.assertIn((node, AK.object, AK.DS), triples)
        self.assertIn((node, AK.scope, Literal("meta")), triples)
        self.assertIn((node, AK.source, Literal("meta-schema")), triples)
        self.assertIn((node, AK.ruleId, Literal("meta.axiom.ent-disjoint-ds")), triples)
        self.assertIn((node, AK.derived, Literal(False)), triples)

    def test_disjoint_and_equivalent_kinds_are_explicit_only(self):
        derived = derive_axioms(load_schema(V2_SCHEMA_PATH))
        kinds = {axiom.kind for axiom in derived}
        self.assertEqual(kinds, {"subClassOf", "inverseOf", "domain", "range"})
        self.assertFalse(kinds & set(EXPLICIT_ONLY_KINDS))
        self.assertTrue(all(axiom.derived for axiom in derived))
        self.assertTrue(all(axiom.scope == "meta" for axiom in derived))

    def test_subclass_of_derived_from_classes_is_not_duplicated_in_axioms(self):
        data = v2_schema_data(lambda schema: schema.__setitem__("axioms", {
            "bsd-l1-subclass": {
                "kind": "subClassOf",
                "subject": "BSD-L1",
                "object": "BSD",
                "scope": "meta",
                "source": "meta-schema",
                "rule_id": "meta.axiom.bsd-l1-subclass",
            },
        }))
        derived = derive_axioms(data)
        self.assertIn(("BSD-L1", "subClassOf", "BSD"), {axiom.key for axiom in derived})
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_abox_subject_or_object_fails(self):
        abox_terms = ("urn:ai-knowledge:entity:6f2f1c68-0000-5000-8000-000000000000", "APP-A/MS-A/API-A")
        for field in ("subject", "object"):
            for term in abox_terms:
                with self.subTest(field=field, term=term):
                    data = v2_schema_data(lambda schema: schema.__setitem__("axioms", {
                        "abox-axiom": {
                            "kind": "subClassOf",
                            "subject": "TBL",
                            "object": "ENT",
                            "scope": "meta",
                            "source": "meta-schema",
                            "rule_id": "meta.axiom.abox",
                        },
                    }))
                    data["axioms"]["abox-axiom"][field] = term
                    with self.assertRaises(ValueError):
                        validate_axioms(data)

    def test_unknown_kind_fails(self):
        data = v2_schema_data(lambda schema: schema.__setitem__("axioms", {
            "unknown-kind": {
                "kind": "sameAs",
                "subject": "TBL",
                "object": "ENT",
                "scope": "meta",
                "source": "meta-schema",
                "rule_id": "meta.axiom.unknown-kind",
            },
        }))
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_domain_axiom_with_meta_class_subject_fails(self):
        def mutate(schema):
            schema["classes"]["types"].append({
                "hierarchy": "ChargeBill",
                "type": "Charge Bill",
                "perspective": "data",
                "layer": "system",
                "label": "收费单",
            })
            schema["profiles"]["entity"]["hierarchy_fields"]["ChargeBill"] = {
                "required": ["id"],
                "optional": [],
                "forbidden": [],
            }
            schema["axioms"] = {
                "domain-subclass": {
                    "kind": "subClassOf",
                    "subject": "ENT",
                    "object": "ChargeBill",
                    "scope": "domain",
                    "source": "domain-schema",
                    "rule_id": "domain.axiom.ent-subclass-chargebill",
                },
            }

        data = v2_schema_data(mutate)
        with self.assertRaises(ValueError):
            validate_axioms(data, scope="domain")

    def test_inverse_bridge_reaches_the_runtime_ontology_graph(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            layers = ("company", "solution", "system", "application")
            for layer in layers:
                (root / layer / "knowledge").mkdir(parents=True)
            config = {
                "repo_root": root,
                "doc_roots": [root / layer for layer in layers],
                "workspace": str(root),
            }
            bundle = build_graph_bundle(config, load_schema(V2_SCHEMA_PATH), [])

        self.assertIn((AK.parent, OWL.inverseOf, AK.children), bundle.ontology)
        self.assertIn((AK.parent, AK.reverse, AK.children), bundle.ontology)
        self.assertTrue(bundle.sources_for((AK.parent, OWL.inverseOf, AK.children)))
        for graph in (bundle.asserted, bundle.inferred, bundle.federation):
            self.assertNotIn((AK.parent, OWL.inverseOf, AK.children), graph)

    def test_owlrl_infers_the_declared_reverse_relation(self):
        ontology = Graph()
        for triple in axiom_triples(load_schema(V2_SCHEMA_PATH)):
            ontology.add(triple)
        asserted = Graph()
        x = URIRef("https://example.test/x")
        y = URIRef("https://example.test/y")
        asserted.add((x, RDF.type, AK.Entity))
        asserted.add((y, RDF.type, AK.Entity))
        asserted.add((x, AK.parent, y))
        source_map = {
            triple: (source("src-" + str(index)),)
            for index, triple in enumerate(tuple(ontology) + tuple(asserted))
        }

        result = run_owlrl(ontology, asserted, source_map=source_map, build_id="build-axiom")

        self.assertEqual(result.status.value, "PASS")
        target = (y, AK.children, x)
        self.assertIn(target, result.graph)
        record = next(item for item in result.provenance if item.triple == target)
        self.assertEqual(record.rule_id, "owl:inverseOf")
        self.assertIn((AK.parent, OWL.inverseOf, AK.children), set(record.premises))


if __name__ == "__main__":
    unittest.main()
