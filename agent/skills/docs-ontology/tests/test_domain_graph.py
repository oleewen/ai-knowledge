"""Domain class resolution, graph typing, and entity query projection."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import yaml
from rdflib import Literal, URIRef
from rdflib.namespace import OWL, RDF, XSD

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR), str(REPO_ROOT / "agent/scripts/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.compose import compose_schemas  # noqa: E402
from ontology import cli as cli_module  # noqa: E402
from ontology.graph import AK, behavior_iri, build_graph_bundle, entity_iri  # noqa: E402
from ontology.model import GraphIRI, Quad, Source, Term, TermKind  # noqa: E402
from ontology.query import entity as query_entity  # noqa: E402
from ontology.schema import Schema, load_meta_schema, resolve_domain_class, schema_source_hash  # noqa: E402
from ontology.status import ValidationStatus  # noqa: E402
from ontology.store import StrictStore  # noqa: E402


def _domain_document(meta: Schema) -> dict:
    return {
        "schema_version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/test-repo",
        "namespace": "urn:ai-knowledge:domain:test-repo:",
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
                "properties": ["charge_amount"],
            }
        },
        "properties": {
            "meta": {},
            "data": {"charge_amount": {"label": "应收金额", "datatype": "xsd:decimal"}},
            "relations": {},
        },
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {},
        "axioms": {},
        "build": {},
    }


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _source(path: str, full_id: str, body: str) -> Source:
    file_hash = _hash(body)
    source_hash = _hash(path + full_id + body)
    return Source(
        source_id="src-" + source_hash[:32],
        path=path,
        title_path="收费单",
        line_start=1,
        line_end=max(1, len(body.splitlines())),
        file_hash=file_hash,
        line_hash=file_hash,
        source_hash=source_hash,
        full_id=full_id,
    )


def _term(value):
    if isinstance(value, Literal):
        return Term(TermKind.LITERAL, str(value), str(value.datatype) if value.datatype else None, value.language)
    return Term(TermKind.IRI, str(value))


def _quad(subject, predicate, obj, source: Source) -> Quad:
    return Quad(
        GraphIRI.ASSERTED,
        _term(subject),
        _term(predicate),
        _term(obj),
        (source,),
    )


class DomainGraphTests(unittest.TestCase):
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
        domain_path.write_text(
            json.dumps(_domain_document(self.meta), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.domain = Schema(_domain_document(self.meta), domain_path)
        self.composed = compose_schemas(self.meta, self.domain)
        self.config = {
            "repo_root": self.root,
            "doc_root": self.docs,
            "knowledge_root": self.docs / "knowledge",
            "workspace": str(self.root),
        }

    def tearDown(self):
        self.temp.cleanup()

    def write_entity(self, *, type_id: str = "ChargeBill", hierarchy: str = "ENT") -> Path:
        path = self.docs / "knowledge" / "ENT-CHARGE-BILL" / "ENT-CHARGE-BILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = {
            "ontology": {
                "schema_version": 1,
                "full_id": "ENT-CHARGE-BILL",
                "type": type_id,
                "title": "收费单",
                "description": "已核实。",
                "tags": ["data", hierarchy],
                "timestamp": "2026-12-10T00:00:00+08:00",
                "hierarchy": hierarchy,
            }
        }
        path.write_text(
            "---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False) + "---\n\n# 收费单\n",
            encoding="utf-8",
        )
        return path

    def test_resolve_domain_class_maps_id_to_domain_and_meta_iri(self):
        resolved = resolve_domain_class(self.composed, "ChargeBill")
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved.class_id, "ChargeBill")
        self.assertEqual(resolved.hierarchy, "ENT")
        self.assertEqual(resolved.domain_class, "urn:ai-knowledge:domain:test-repo:ChargeBill")
        self.assertEqual(resolved.meta_class, f"{self.meta['namespace']['ontology']}ENT")

    def test_domain_entity_uses_class_id_and_emits_both_class_types(self):
        self.write_entity()
        bundle = build_graph_bundle(self.config, self.composed, None)
        node = entity_iri(self.composed, "ENT-CHARGE-BILL")
        domain_class = URIRef("urn:ai-knowledge:domain:test-repo:ChargeBill")
        meta_class = URIRef(f"{self.meta['namespace']['ontology']}ENT")
        self.assertIn((node, RDF.type, domain_class), bundle.asserted)
        self.assertIn((node, RDF.type, meta_class), bundle.asserted)
        self.assertIn((node, AK.type, Literal("ChargeBill")), bundle.asserted)
        self.assertNotIn((node, AK.type, Literal("收费单")), bundle.asserted)
        self.assertEqual(bundle.report.status, ValidationStatus.PASS)

    def test_unknown_domain_type_fails(self):
        self.write_entity(type_id="UnknownBill")
        bundle = build_graph_bundle(self.config, self.composed, None)
        self.assertEqual(bundle.report.status, ValidationStatus.FAIL)
        self.assertIn("domain.type", "\n".join(bundle.report.messages))

    def test_domain_type_hierarchy_mismatch_fails(self):
        self.write_entity(hierarchy="TBL")
        bundle = build_graph_bundle(self.config, self.composed, None)
        self.assertEqual(bundle.report.status, ValidationStatus.FAIL)
        self.assertIn("domain.hierarchy", "\n".join(bundle.report.messages))

    def test_entity_query_returns_meta_domain_class_and_hierarchy(self):
        full_id = "ENT-CHARGE-BILL"
        node = URIRef("urn:ai-knowledge:entity:charge-bill")
        source = _source("docs/knowledge/ENT-CHARGE-BILL/ENT-CHARGE-BILL.md", full_id, "收费单")
        meta_class = URIRef(f"{self.meta['namespace']['ontology']}ENT")
        domain_class = URIRef("https://example.org/billing#ChargeBill")
        quads = [
            _quad(node, RDF.type, AK.Entity, source),
            _quad(node, RDF.type, meta_class, source),
            _quad(node, RDF.type, domain_class, source),
            _quad(node, AK.metaClass, meta_class, source),
            _quad(node, AK.domainClass, domain_class, source),
            _quad(node, AK.hierarchy, Literal("ENT"), source),
            _quad(node, AK.id, Literal("ENT-CHARGE-BILL"), source),
            _quad(node, AK.fullId, Literal(full_id), source),
            _quad(node, AK.type, Literal("ChargeBill"), source),
            _quad(node, AK.title, Literal("收费单"), source),
            _quad(node, AK.description, Literal("已核实。"), source),
            _quad(node, AK.timestamp, Literal("2026-12-10T00:00:00+08:00", datatype=XSD.dateTime), source),
        ]
        db_path = self.docs / ".knowledge-index" / "knowledge.sqlite3"
        db_path.parent.mkdir(parents=True)
        store = StrictStore(db_path)
        try:
            store.initialize()
            for quad in quads:
                store.add_quad(quad)
            store.set_meta("build_status", "PASS")
            store.set_meta("fts_status", "PASS")
        finally:
            store.close()
        result = query_entity(
            {
                **self.config,
                "schema_path": self.meta.path,
                "db_path": db_path,
                "compatibility_mode": False,
            },
            full_id,
        )
        self.assertEqual(result.results[0]["full_id"], full_id)
        self.assertEqual(result.results[0]["type"], "ChargeBill")
        self.assertEqual(result.results[0]["hierarchy"], "ENT")
        self.assertEqual(result.results[0]["meta_class"], f"{self.meta['namespace']['ontology']}ENT")
        self.assertEqual(result.results[0]["domain_class"], "https://example.org/billing#ChargeBill")

    def test_validate_cli_uses_composed_domain_schema(self):
        charge_bill = self.write_entity()
        charge_bill.write_text(
            charge_bill.read_text(encoding="utf-8") + "\n## 关系\n\n- implements_to: DS-TEST\n",
            encoding="utf-8",
        )
        for full_id, hierarchy, type_id, relations in (
            ("DS-TEST", "DS", "Data Store", "- implements_to: MDG-TEST\n"),
            ("MDG-TEST", "MDG", "Master Data Domain", ""),
        ):
            path = self.docs / "knowledge" / full_id / f"{full_id}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            metadata = {
                "ontology": {
                    "schema_version": 1,
                    "full_id": full_id,
                    "type": type_id,
                    "title": full_id,
                    "description": "已核实。",
                    "tags": ["data", hierarchy],
                    "timestamp": "2026-12-10T00:00:00+08:00",
                    "hierarchy": hierarchy,
                }
            }
            path.write_text(
                "---\n"
                + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False)
                + "---\n\n# 实体\n\n## 关系\n\n"
                + relations,
                encoding="utf-8",
            )
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = cli_module.main([
                "validate",
                "--docs-dir",
                str(self.docs),
                "--schema",
                str(self.meta.path),
                "--perspective",
                "business",
                "--json",
            ])
        self.assertEqual(code, 0, stdout.getvalue())
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["status"], "PASS")

    def test_domain_class_markers_support_custom_namespace(self):
        document = _domain_document(self.meta)
        document["namespace"] = "https://example.org/billing#"
        domain_path = self.docs / "ontology" / "schema.json"
        domain_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        composed = compose_schemas(self.meta, Schema(document, domain_path))
        self.write_entity()
        bundle = build_graph_bundle(self.config, composed, None)
        node = entity_iri(composed, "ENT-CHARGE-BILL")
        self.assertIn(
            (node, AK.domainClass, URIRef("https://example.org/billing#ChargeBill")),
            bundle.asserted,
        )
        self.assertIn(
            (node, AK.metaClass, URIRef(f"{self.meta['namespace']['ontology']}ENT")),
            bundle.asserted,
        )
        self.assertIn((node, AK.hierarchy, Literal("ENT")), bundle.asserted)

    def test_bsd_level_domain_class_uses_abstract_meta_type(self):
        document = _domain_document(self.meta)
        document["classes"]["BusinessSubdomain"] = {
            "label": "业务子域",
            "hierarchy": "BSD-L1",
            "subClassOf": "meta:BSD-L1",
        }
        domain_path = self.docs / "ontology" / "schema.json"
        domain_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        composed = compose_schemas(self.meta, Schema(document, domain_path))
        path = self.docs / "knowledge" / "BSD-L1-TEST" / "BSD-L1-TEST.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = {
            "ontology": {
                "schema_version": 1,
                "full_id": "BSD-L1-TEST",
                "type": "BusinessSubdomain",
                "title": "业务子域",
                "description": "已核实。",
                "tags": ["business", "BSD-L1"],
                "timestamp": "2026-12-10T00:00:00+08:00",
                "hierarchy": "BSD-L1",
            }
        }
        path.write_text(
            "---\n" + yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False) + "---\n\n# 业务子域\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, composed, None)
        node = entity_iri(composed, "BSD-L1-TEST")
        self.assertEqual(bundle.report.status, ValidationStatus.PASS, bundle.report.messages)
        self.assertIn((node, AK.type, Literal("BusinessSubdomain")), bundle.asserted)

    def test_domain_behavior_and_axiom_use_domain_namespace(self):
        document = _domain_document(self.meta)
        document["classes"]["Receipt"] = {
            "label": "收据",
            "hierarchy": "ENT",
            "subClassOf": f"{self.meta['namespace']['ontology']}ENT",
        }
        document["behaviors"]["collect"] = {
            "label": "收款",
            "owner_class": "ChargeBill",
            "kind": "action",
        }
        document["axioms"]["charge-bill-disjoint-receipt"] = {
            "kind": "disjointWith",
            "subject": "ChargeBill",
            "object": "Receipt",
            "scope": "domain",
            "source": "domain-schema",
            "rule_id": "domain.disjoint",
        }
        domain_path = self.docs / "ontology" / "schema.json"
        domain_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        composed = compose_schemas(self.meta, Schema(document, domain_path))
        bundle = build_graph_bundle(self.config, composed, [])
        domain_namespace = "urn:ai-knowledge:domain:test-repo:"
        behavior = behavior_iri("collect", domain_namespace)
        charge_bill = URIRef(f"{domain_namespace}ChargeBill")
        receipt = URIRef(f"{domain_namespace}Receipt")
        self.assertIn((behavior, AK.ownerClass, charge_bill), bundle.ontology)
        self.assertIn((charge_bill, OWL.disjointWith, receipt), bundle.ontology)
        self.assertTrue(bundle.sources_for((behavior, RDF.type, AK.Behavior)))
        self.assertTrue(bundle.sources_for((charge_bill, OWL.disjointWith, receipt)))


if __name__ == "__main__":
    unittest.main()
