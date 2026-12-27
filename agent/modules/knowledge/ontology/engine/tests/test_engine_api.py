"""Engine package standalone tests: validate without Storage; no skill/dev imports."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
_AGENT = _HERE.parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.ontology.engine import validation  # noqa: E402
from modules.knowledge.ontology.engine import profile as engine_profile  # noqa: E402
from modules.knowledge.ontology.engine import schema  # noqa: E402
from modules.knowledge.ontology.model.status import ValidationStatus  # noqa: E402


class EngineApiTests(unittest.TestCase):
    def test_shacl_without_storage(self):
        from rdflib import Graph, Literal, Namespace
        from rdflib.namespace import RDF, SH

        ex = Namespace("https://example.test/ontology#")
        ontology, asserted, shapes = Graph(), Graph(), Graph()
        ontology.add((ex.ext, ex.subPropertyOf, ex.label))
        asserted.add((ex.entity, ex.ext, Literal("v")))
        shapes.add((ex.shape, RDF.type, SH.NodeShape))
        shapes.add((ex.shape, SH.targetClass, ex.entity))
        shapes.add((ex.shape, SH.property, ex.pshape))
        shapes.add((ex.pshape, SH.path, ex.ext))
        shapes.add((ex.pshape, SH.minCount, Literal(1)))
        report = validation.run_shacl(ontology, asserted, shapes)
        self.assertEqual(report.status, ValidationStatus.PASS)
        self.assertNotIn("modules.knowledge.ontology.storage", sys.modules)

    def test_engine_schema_generates_manually(self):
        result = schema.generate_artifacts(
            schema.DEFAULT_SCHEMA_PATH,
            Path(tempfile.mkdtemp(prefix="engine-schema-")),
        )
        self.assertEqual(set(result.files), {"vocabulary.ttl", "shapes.ttl", "profile.schema.json", "capabilities.json"})

    def test_generated_artifacts_match_current_schema_and_generator(self):
        repo = _HERE.parents[6]
        generated = repo / "agent/modules/knowledge/ontology/model/generated"
        with tempfile.TemporaryDirectory(prefix="engine-schema-digest-") as tmp:
            result = schema.generate_artifacts(schema.DEFAULT_SCHEMA_PATH, Path(tmp))
            for name in ("vocabulary.ttl", "shapes.ttl", "profile.schema.json", "capabilities.json"):
                with self.subTest(artifact=name):
                    committed = generated / name
                    self.assertTrue(committed.is_file(), committed)
                    self.assertEqual(result.files[name].read_bytes(), committed.read_bytes())
            self.assertEqual(result.source_hash, "b973021d2adb72b441d86a3e873b98a262ff14d53c494d82a52cb82f5900a6b9")

    def test_derived_domain_range_rejects_unregistered_endpoint(self):
        """派生公理的 domain/range 端点必须登记在 classes.types。"""
        import copy
        import json

        data = json.loads(schema.DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
        mutate = copy.deepcopy(data)
        mutate["properties"]["relations"]["settles_to"] = {
            "label": "结算至", "verb": "settles_to", "reverse": "settled_by",
            "domain": "ChargeBill", "range": "Settlement", "description": "收费单结算到结算单",
        }
        with self.assertRaisesRegex(ValueError, "references unknown class"):
            schema.validate_axioms(mutate)

    def test_derived_domain_range_accepts_registered_endpoints(self):
        import copy
        import json

        data = json.loads(schema.DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
        mutate = copy.deepcopy(data)
        mutate["classes"]["types"].append({
            "hierarchy": "CMP2", "type": "Registered", "perspective": "technical",
            "layer": "application", "label": "已登记类",
        })
        mutate["properties"]["relations"]["settles_to"] = {
            "label": "结算至", "verb": "settles_to", "reverse": "settled_by",
            "domain": "CMP2", "range": "APP", "description": "收费单结算到结算单",
        }
        schema.validate_axioms(mutate)

    def test_derived_axiom_counts_for_current_schema(self):
        data = schema.default_schema_data()
        derived = schema.derive_axioms(data)
        kinds = {item.kind for item in derived}
        self.assertEqual(kinds, {"inverseOf", "subClassOf"})
        self.assertEqual(len(derived), 9)
        self.assertGreaterEqual(len(derived), 1)
        self.assertFalse(any("settle" in item.subject or "settle" in item.object for item in derived))

    def _domain_schema(self):
        from modules.knowledge.ontology.engine.schema import Schema

        meta = schema.load_schema(schema.DEFAULT_SCHEMA_PATH)
        sha = schema.schema_source_hash(schema.DEFAULT_SCHEMA_PATH)
        data = {
            "version": "2.0.0", "ontology_id": "ai-knowledge/domain/test-repo",
            "namespace": "urn:ai-knowledge:domain:test-repo:",
            "extends": {"id": meta["ontology_id"], "version": meta["version"], "sha256": sha},
            "classes": {
                "ChargeBill": {"hierarchy": "ENT", "subClassOf": "meta:ENT", "label": "收费单"},
                "Settlement": {"hierarchy": "ENT", "subClassOf": "meta:ENT", "label": "结算单"},
            },
            "properties": {"meta": {}, "data": {}, "relations": {
                "settles_to": {"verb": "settles_to", "reverse": "settled_by", "label": "结算至",
                               "description": "收费单结算到结算单", "domain": "ChargeBill", "range": "Settlement"},
            }},
            "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
            "behaviors": {}, "axioms": {}, "build": {},
        }
        return meta, Schema(data, Path("domain-schema.json"))

    def test_domain_relation_from_domain_schema_enters_allowed_graph(self):
        from modules.knowledge.ontology.engine import graph

        meta, domain = self._domain_schema()
        from modules.knowledge.ontology.engine.compose import compose_schemas
        composed = compose_schemas(meta, domain)
        allowed, _inverse, _back, _one = graph._relation_rules(composed)
        self.assertIn(("ChargeBill", "Settlement"), allowed["settles_to"])
        self.assertIn(("Settlement", "ChargeBill"), allowed["settled_by"])

    def test_domain_relation_validates_entities_in_graph(self):
        import yaml

        from modules.knowledge.ontology.engine import graph

        meta, domain = self._domain_schema()
        from modules.knowledge.ontology.engine.compose import compose_schemas
        composed = compose_schemas(meta, domain)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            (docs / "knowledge").mkdir(parents=True)

            def write(entity_id, type_id, relations=""):
                payload = {"ontology": {
                    "version": 1, "id": entity_id, "type": type_id, "title": entity_id,
                    "description": "已核实。", "tags": ["data", "ENT"],
                    "timestamp": "2026-12-10T00:00:00+08:00", "hierarchy": "ENT",
                }}
                path = docs / "knowledge" / entity_id / f"{entity_id}.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "---\n" + yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
                    + "---\n\n# 实体\n\n## 关系\n\n" + relations,
                    encoding="utf-8",
                )

            write("ENT-CB", "ChargeBill", "- settles_to: ENT-ST\n")
            write("ENT-ST", "Settlement", "- settled_by: ENT-CB\n")
            config = {"repo_root": root, "doc_root": docs,
                      "knowledge_root": docs / "knowledge", "workspace": str(root)}
            bundle = graph.build_graph_bundle(config, composed, None)
            messages = "\n".join(str(item) for item in bundle.report.messages)
            self.assertEqual(bundle.report.status, ValidationStatus.PASS, messages)
            self.assertIn("relations.allowed: settles_to -> ENT-ST", messages)

    def test_domain_relation_rejects_wrong_endpoint_class(self):
        import yaml

        from modules.knowledge.ontology.engine import graph

        meta, domain = self._domain_schema()
        from modules.knowledge.ontology.engine.compose import compose_schemas
        composed = compose_schemas(meta, domain)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            (docs / "knowledge").mkdir(parents=True)

            def write(entity_id, type_id, relations=""):
                payload = {"ontology": {
                    "version": 1, "id": entity_id, "type": type_id, "title": entity_id,
                    "description": "已核实。", "tags": ["data", "ENT"],
                    "timestamp": "2026-12-10T00:00:00+08:00", "hierarchy": "ENT",
                }}
                path = docs / "knowledge" / entity_id / f"{entity_id}.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "---\n" + yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
                    + "---\n\n# 实体\n\n## 关系\n\n" + relations,
                    encoding="utf-8",
                )

            # settles_to 只允许 ChargeBill -> Settlement；ChargeBill -> ChargeBill 应被拒
            write("ENT-CB", "ChargeBill", "- settles_to: ENT-CB2\n")
            write("ENT-CB2", "ChargeBill", "- settled_by: ENT-CB\n")
            config = {"repo_root": root, "doc_root": docs,
                      "knowledge_root": docs / "knowledge", "workspace": str(root)}
            bundle = graph.build_graph_bundle(config, composed, None)
            messages = "\n".join(str(item) for item in bundle.report.messages)
            self.assertEqual(bundle.report.status, ValidationStatus.FAIL, messages)
            self.assertIn("relations.allowed: 不允许", messages)

    def _meta_graph_bundle(self, vc_relations, *, legacy=False):
        import yaml

        from modules.knowledge.ontology.engine import graph

        meta = schema.load_schema(schema.DEFAULT_SCHEMA_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            (docs / "knowledge").mkdir(parents=True)

            def write(entity_id, type_id, hierarchy, relations=""):
                payload = {"ontology": {
                    "version": 1, "id": entity_id, "type": type_id, "title": entity_id,
                    "description": "已核实。", "tags": ["x"],
                    "timestamp": "2026-12-10T00:00:00+08:00", "hierarchy": hierarchy,
                }}
                path = docs / "knowledge" / entity_id / f"{entity_id}.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "---\n" + yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
                    + "---\n\n# 实体\n\n## 关系\n\n" + relations,
                    encoding="utf-8",
                )

            if legacy:
                write("EC-A", "Enterprise Capability", "EC", "- implements_to: VC-A\n")
            else:
                write("BD-A", "Business Domain", "BD", "- supports_to: VC-A\n")
            write("VC-A", "Value Chain", "VC", vc_relations)
            config = {"repo_root": root, "doc_root": docs,
                      "knowledge_root": docs / "knowledge", "workspace": str(root)}
            return graph.build_graph_bundle(config, meta, None)

    def test_direct_ec_to_vc_is_not_a_current_relation(self):
        bundle = self._meta_graph_bundle("- implemented_by: EC-A\n", legacy=True)
        self.assertEqual(bundle.report.status, ValidationStatus.FAIL)
        self.assertIn("relations.allowed", str(bundle.report.messages))

    def test_missing_reverse_edge_fails(self):
        bundle = self._meta_graph_bundle("")
        messages = "\n".join(str(item) for item in bundle.report.messages)
        self.assertEqual(bundle.report.status, ValidationStatus.FAIL, messages)
        self.assertIn("relations.reverse: 缺少 VC-A.supported_by -> BD-A", messages)

    def test_declared_reverse_edge_passes(self):
        bundle = self._meta_graph_bundle("- supported_by: BD-A\n")
        messages = "\n".join(str(item) for item in bundle.report.messages)
        self.assertEqual(bundle.report.status, ValidationStatus.PASS, messages)

    def test_profile_parses_nested_v2_without_dev_tools(self):
        profile = engine_profile.parse_ontology_profile({
            "ontology": {
                "version": 1,
                "id": "APP-A",
                "type": "Application",
                "title": "A",
                "description": "d",
                "tags": ["a"],
                "timestamp": "2026-12-10T10:00:00+08:00",
                "hierarchy": "APP",
            }
        })
        self.assertEqual(profile.id, "APP-A")
        self.assertNotIn("knowledge_validation", sys.modules)


if __name__ == "__main__":
    unittest.main()
