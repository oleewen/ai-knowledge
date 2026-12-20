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
            self.assertEqual(result.source_hash, "f7382a4f3d7418e3114d9489586cf15dc4a61ea328e5debdb5ad54c007c642b3")

    def test_derived_domain_range_rejects_unregistered_endpoint(self):
        """派生公理的 domain/range 端点必须登记在 classes.types。"""
        import copy
        import json

        data = json.loads(schema.DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
        mutate = copy.deepcopy(data)
        mutate["properties"]["relations"]["settles_to"]["domain"] = "ChargeBill"
        mutate["properties"]["relations"]["settles_to"]["range"] = "Settlement"
        mutate["properties"]["relations"]["settles_to"].pop("deferral", None)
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
        mutate["properties"]["relations"]["settles_to"]["domain"] = "CMP2"
        mutate["properties"]["relations"]["settles_to"]["range"] = "APP"
        mutate["properties"]["relations"]["settles_to"].pop("deferral", None)
        schema.validate_axioms(mutate)

    def test_derived_axiom_counts_for_current_schema(self):
        data = schema.default_schema_data()
        derived = schema.derive_axioms(data)
        kinds = {item.kind for item in derived}
        self.assertEqual(kinds, {"inverseOf", "subClassOf"})
        self.assertEqual(len(derived), 10)
        self.assertTrue(all(item.subject != "settles_to" or item.kind == "inverseOf" for item in derived))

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
