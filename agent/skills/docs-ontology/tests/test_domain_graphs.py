"""Five-graph roles and scope semantics."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from rdflib import Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR), str(REPO_ROOT / "agent/scripts/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology import cli as cli_module  # noqa: E402
from ontology.compose import compose_schemas  # noqa: E402
from ontology.graph import AK, build_graph_bundle, entity_iri  # noqa: E402
from ontology.model import GRAPH_ROWS, GraphIRI, Quad, Source, Term, TermKind  # noqa: E402
from ontology.query import load_dataset  # noqa: E402
from ontology.schema import Schema, load_meta_schema, schema_source_hash  # noqa: E402
from ontology.store import StrictStore  # noqa: E402


def _domain_document(meta: Schema) -> dict:
    return {
        "schema_version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/graphs-test",
        "namespace": "urn:ai-knowledge:domain:graphs-test:",
        "extends": {
            "id": meta["ontology_id"],
            "version": meta["schema_version"],
            "sha256": schema_source_hash(meta.path),
        },
        "classes": {
            "ChargeBill": {
                "label": "收费单",
                "hierarchy": "ENT",
                "subClassOf": f"{meta['namespace']['ontology']}ENT",
            }
        },
        "properties": {"meta": {}, "data": {}, "relations": {}},
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {},
        "axioms": {},
        "build": {},
    }


def _term(value):
    if isinstance(value, Literal):
        return Term(TermKind.LITERAL, str(value), str(value.datatype) if value.datatype else None, value.language)
    return Term(TermKind.IRI, str(value))


def _quad(graph: GraphIRI, subject, predicate, obj, source: Source) -> Quad:
    return Quad(graph, _term(subject), _term(predicate), _term(obj), (source,))


class FiveGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load_meta_schema(REPO_ROOT, "agent")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.docs = self.root / "docs"
        (self.docs / "knowledge").mkdir(parents=True)
        domain_path = self.docs / "ontology" / "schema.json"
        domain_path.parent.mkdir(parents=True)
        domain_path.write_text(json.dumps(_domain_document(self.meta), ensure_ascii=False), encoding="utf-8")
        self.domain = Schema(_domain_document(self.meta), domain_path)
        self.composed = compose_schemas(self.meta, self.domain)
        self.config = {
            "repo_root": self.root,
            "doc_root": self.docs,
            "knowledge_root": self.docs / "knowledge",
            "workspace": str(self.root),
            "domain_gate": True,
        }

    def tearDown(self):
        self.temp.cleanup()

    def write_entity(self) -> None:
        path = self.docs / "knowledge" / "ENT-CHARGE-BILL" / "ENT-CHARGE-BILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = {
            "ontology": {
                "schema_version": 1,
                "full_id": "ENT-CHARGE-BILL",
                "type": "ChargeBill",
                "title": "收费单",
                "description": "已核实。",
                "tags": ["data", "ENT"],
                "timestamp": "2026-12-10T00:00:00+08:00",
                "hierarchy": "ENT",
            }
        }
        path.write_text(
            "---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False) + "---\n\n# 收费单\n",
            encoding="utf-8",
        )

    def test_graph_rows_are_exactly_five(self):
        self.assertEqual(
            [name for name, _iri in GRAPH_ROWS],
            ["meta", "domain", "asserted", "inferred", "federation"],
        )
        self.assertEqual(
            [GraphIRI[name.upper()].value for name, _iri in GRAPH_ROWS],
            [iri for _name, iri in GRAPH_ROWS],
        )

    def test_bundle_keeps_meta_domain_and_asserted_roles_separate(self):
        self.write_entity()
        bundle = build_graph_bundle(self.config, self.composed, None)
        meta_class = URIRef(f"{self.meta['namespace']['ontology']}ENT")
        domain_class = URIRef("urn:ai-knowledge:domain:graphs-test:ChargeBill")
        entity = entity_iri(self.composed, "ENT-CHARGE-BILL")
        self.assertIn((meta_class, RDF.type, RDFS.Class), bundle.meta)
        self.assertNotIn((meta_class, RDF.type, RDFS.Class), bundle.domain)
        self.assertIn((domain_class, RDF.type, RDFS.Class), bundle.domain)
        self.assertNotIn((domain_class, RDF.type, RDFS.Class), bundle.meta)
        self.assertIn((entity, RDF.type, domain_class), bundle.asserted)

    def test_load_dataset_scope_domain_excludes_meta_and_asserted(self):
        source = Source(
            source_id="src-" + "1" * 32,
            path="docs/schema.json",
            title_path="schema",
            line_start=1,
            line_end=1,
            file_hash="1" * 64,
            line_hash="2" * 64,
            source_hash="3" * 64,
            full_id="ENT-TEST",
        )
        db_path = self.docs / ".knowledge-index" / "scope.sqlite3"
        db_path.parent.mkdir(parents=True)
        meta_class = URIRef(f"{self.meta['namespace']['ontology']}ENT")
        domain_class = URIRef("urn:ai-knowledge:domain:graphs-test:ChargeBill")
        entity = URIRef("urn:ai-knowledge:entity:test")
        store = StrictStore(db_path)
        try:
            store.initialize()
            store.add_quad(_quad(GraphIRI.META, meta_class, RDF.type, RDFS.Class, source))
            store.add_quad(_quad(GraphIRI.DOMAIN, domain_class, RDF.type, RDFS.Class, source))
            store.add_quad(_quad(GraphIRI.ASSERTED, entity, RDF.type, domain_class, source))
        finally:
            store.close()
        dataset = load_dataset({
            **self.config,
            "schema_path": self.meta.path,
            "db_path": db_path,
            "scope": "domain",
        })
        names = {str(graph.identifier) for graph in dataset.graphs()} - {"urn:x-rdflib:default"}
        self.assertEqual(names, {GraphIRI.DOMAIN.value})
        domain_graph = dataset.graph(GraphIRI.DOMAIN.value)
        self.assertIn((domain_class, RDF.type, RDFS.Class), domain_graph)
        self.assertEqual(len(dataset.graph(GraphIRI.ASSERTED.value)), 0)

    def test_cli_accepts_scope_and_config_records_it(self):
        parser = cli_module.build_parser()
        args = parser.parse_args([
            "validate",
            "--scope",
            "meta",
            "--docs-dir",
            str(self.docs),
        ])
        self.assertEqual(cli_module._config(args)["scope"], "meta")
        for scope in ("meta", "domain", "instance", "all"):
            args = parser.parse_args(["validate", "--scope", scope, "--docs-dir", str(self.docs)])
            self.assertEqual(cli_module._config(args)["scope"], scope)


if __name__ == "__main__":
    unittest.main()
