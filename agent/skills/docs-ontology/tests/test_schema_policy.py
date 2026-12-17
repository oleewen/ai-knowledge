"""Machine-schema policy keys must be consumed or fail on drift."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[3]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
for path in (str(SCRIPTS_DIR), str(REPO_ROOT / "agent/dev/tooling/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from rdflib import Literal, Namespace  # noqa: E402

from ontology import graph as graph_module  # noqa: E402
from ontology import inference as inference_module  # noqa: E402
from ontology.schema import _build_shapes, _check_schema_tree, load_schema  # noqa: E402

SCHEMA_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
META_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.schema.json"
V2_SCHEMA_PATH = SCHEMA_PATH


class SchemaPolicyTests(unittest.TestCase):
    def test_graph_namespaces_match_the_schema_namespace(self):
        schema = load_schema(SCHEMA_PATH)
        self.assertEqual(str(graph_module.AK), schema["namespace"]["ontology"])
        self.assertEqual(str(graph_module.SH), schema["namespace"]["shacl"])

    def test_entity_iri_template_matches_the_python_prefix(self):
        schema = load_schema(SCHEMA_PATH)
        template = schema["namespace"]["entity_iri_template"]
        self.assertTrue(template.startswith(graph_module._ENTITY_PREFIX), template)
        self.assertIn("{uuid5}", template)
        iri = graph_module.entity_iri(schema, "APP-A/MS-A/API-A")
        self.assertTrue(str(iri).startswith(graph_module._ENTITY_PREFIX))

    def test_inference_policy_matches_the_effective_engine(self):
        schema = load_schema(SCHEMA_PATH)
        inference = schema["inference"]
        self.assertEqual(inference["engine"], "owlrl")
        self.assertIsNotNone(inference_module.DeductiveClosure)
        self.assertEqual(inference["input_graph"], "asserted")
        self.assertEqual(inference["output_graph"], "inferred")
        self.assertTrue(inference["provenance_required"])
        self.assertTrue(inference["materialize_inverse_properties"])

    def test_paths_policy_matches_identity_derivation(self):
        schema = load_schema(SCHEMA_PATH)
        paths = schema["paths"]
        self.assertEqual(paths["rule"], "derived_from_full_id_and_hierarchy")
        self.assertEqual(paths["legacy_paths"], "read_only_during_migration")
        self.assertIs(paths["full_id_is_href"], False)

    def test_profile_field_entries_only_declare_effective_keys(self):
        schema = load_schema(SCHEMA_PATH)
        for hierarchy, spec in schema["profiles"]["entity"]["hierarchy_fields"].items():
            self.assertTrue(set(spec) <= {"required", "optional", "forbidden"}, hierarchy)

    def test_cardinality_exactly_one_is_declared_and_consumed(self):
        data = json.loads(V2_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertIn("exactly_one", data["cardinality"])
        data["cardinality"]["exactly_one"] = [
            {"source": "APP", "verb": "implements_to", "target": "SYS"}
        ]
        shapes = _build_shapes(data)
        sh = Namespace(data["namespace"]["shacl"])
        ak = Namespace(data["namespace"]["ontology"])
        node = ak["APPShape#implements_to"]
        self.assertIn((node, sh.minCount, Literal(1)), shapes)
        self.assertIn((node, sh.maxCount, Literal(1)), shapes)

    def test_meta_schema_rejects_unsupported_keywords(self):
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        _check_schema_tree(meta)
        for keyword, value in (("maxLength", 10), ("allOf", []), ("patternProperties", {})):
            with self.subTest(keyword=keyword):
                broken = json.loads(META_PATH.read_text(encoding="utf-8"))
                broken["properties"]["version"][keyword] = value
                with self.assertRaises(ValueError) as caught:
                    _check_schema_tree(broken)
                self.assertIn("unsupported meta-schema keyword", str(caught.exception))

    def test_meta_schema_keyword_rejection_reaches_load_schema(self):
        import tempfile

        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        meta["properties"]["version"]["maxLength"] = 10
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "schema.schema.json").write_text(json.dumps(meta), encoding="utf-8")
            (tmp_path / "schema.json").write_text(SCHEMA_PATH.read_text(encoding="utf-8"), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                load_schema(tmp_path / "schema.json")
            self.assertIn("unsupported meta-schema keyword", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
