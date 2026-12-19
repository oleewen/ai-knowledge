"""Schema generator contract and legacy semantic-equivalence tests."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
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
SCHEMA_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
FIXTURES_DIR = TESTS_DIR / "fixtures/legacy-artifacts"
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.schema import (  # noqa: E402
    derive_axioms,
    generate_artifacts,
    load_schema,
    properties_data,
    properties_meta,
    properties_relations,
    validate_schema,
)
from support import assert_json_schema  # noqa: E402

AK = Namespace("https://ai-knowledge.local/ontology#")
ARTIFACTS = ("vocabulary.ttl", "shapes.ttl", "profile.schema.json", "capabilities.json")
METADATA_PREDICATES = {AK.sourceHash, AK.generatorVersion, AK.buildId}


def _generated_texts(out_dir: Path) -> dict[str, str]:
    return {
        name: (out_dir / name).read_text(encoding="utf-8")
        for name in ARTIFACTS
    }


def _core_graph(path: Path) -> set:
    graph = Graph().parse(path, format="turtle")
    return {
        triple
        for triple in graph
        if triple[0] != AK.Ontology and triple[1] not in METADATA_PREDICATES
    }


class GeneratorTests(unittest.TestCase):
    def test_generated_artifacts_have_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            result = generate_artifacts(SCHEMA_PATH, out_dir)
            self.assertEqual(set(result.files), set(ARTIFACTS))
            for name, text in _generated_texts(out_dir).items():
                self.assertIn(result.source_hash, text, name)
                self.assertIn(result.generator_version, text, name)
                self.assertIn(result.build_id, text, name)

    def test_profile_schema_accepts_only_nested_ontology_block(self):
        nested = {
            "ontology": {
                "id": "VC-A",
                "type": "Value Chain",
                "title": "示例",
                "description": "说明",
                "timestamp": "2026-12-10T10:00:00+08:00",
                "hierarchy": "VC",
            }
        }
        flat = dict(nested["ontology"])
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generate_artifacts(SCHEMA_PATH, out_dir)
            profile_schema = json.loads((out_dir / "profile.schema.json").read_text(encoding="utf-8"))
        assert_json_schema(nested, profile_schema, profile_schema)
        with self.assertRaises(AssertionError):
            assert_json_schema(flat, profile_schema, profile_schema)

    def test_generator_reads_shacl_namespace_from_schema(self):
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        data["namespace"]["shacl"] = "https://example.test/shacl#"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            schema_path = tmp_path / "schema.json"
            schema_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            out_dir = tmp_path / "out"
            generate_artifacts(schema_path, out_dir)
            graph = Graph().parse(out_dir / "shapes.ttl", format="turtle")
        self.assertIn((None, RDF.type, Namespace("https://example.test/shacl#").NodeShape), graph)

    def test_generator_reads_hash_algorithms_from_schema(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "ontology.schema.hashlib.new", wraps=hashlib.new
        ) as hashlib_new:
            generate_artifacts(SCHEMA_PATH, Path(tmp))
        self.assertEqual([call.args[0] for call in hashlib_new.call_args_list], ["sha256", "sha256"])

    def test_generation_is_semantically_equivalent_to_legacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generate_artifacts(SCHEMA_PATH, out_dir, build_id="equivalence-test")
            self.assertEqual(
                _core_graph(out_dir / "shapes.ttl"),
                _core_graph(FIXTURES_DIR / "shapes.ttl"),
                "shapes.ttl",
            )
            legacy_vocab = _core_graph(FIXTURES_DIR / "vocabulary.ttl")
            v2_vocab = _core_graph(out_dir / "vocabulary.ttl")
            self.assertTrue(
                legacy_vocab <= v2_vocab,
                "v2 vocabulary must be a superset of the legacy vocabulary",
            )

    def test_schema_hash_change_requires_new_build_id(self):
        original = SCHEMA_PATH.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            schema_a = tmp_path / "schema-a.json"
            schema_b = tmp_path / "schema-b.json"
            schema_a.write_text(original, encoding="utf-8")
            changed = json.loads(original)
            changed["classes"]["types"][0]["label"] = "价值链改"
            schema_b.write_text(json.dumps(changed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            result_a = generate_artifacts(schema_a, tmp_path / "a")
            result_b = generate_artifacts(schema_b, tmp_path / "b")

        self.assertNotEqual(result_a.source_hash, result_b.source_hash)
        self.assertNotEqual(result_a.build_id, result_b.build_id)


    def test_generate_stages_then_replaces_without_stray_json(self):
        with tempfile.TemporaryDirectory(prefix="ontology-generate-stage-") as tmp:
            root = Path(tmp)
            skill_scripts = root / "agent/skills/docs-ontology/scripts"
            skill_scripts.parent.mkdir(parents=True)
            shutil.copytree(SCRIPTS_DIR, skill_scripts)

            schema_root = root / "agent/modules/knowledge/ontology/model/schemas"
            schema_root.mkdir(parents=True)
            src_schemas = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas"
            for name in ("schema.json", "schema.schema.json"):
                shutil.copy2(src_schemas / name, schema_root / name)
            for name in ("errors.py", "status.py"):
                shutil.copy2(src_schemas.parent / name, schema_root.parent / name)

            engine_root = root / "agent/modules/knowledge/ontology/engine"
            engine_root.mkdir(parents=True)
            shutil.copy2(
                REPO_ROOT / "agent/modules/knowledge/ontology/engine/schema.py",
                engine_root / "schema.py",
            )

            generated_root = root / "agent/modules/knowledge/ontology/model/generated"
            generated_root.mkdir(parents=True)

            result = subprocess.run(
                [sys.executable, "-B", str(skill_scripts / "generate.py"), "--perspective", "data"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            self.assertTrue((generated_root / "shapes.ttl").is_file())
            self.assertTrue((generated_root / "vocabulary.ttl").is_file())
            self.assertTrue((generated_root / "profile.schema.json").is_file())
            self.assertTrue((generated_root / "capabilities.json").is_file())
            self.assertEqual(
                [item.name for item in generated_root.iterdir() if item.name.startswith("ontology-generate-")],
                [],
            )

            header = (generated_root / "shapes.ttl").read_text(encoding="utf-8").splitlines()[:4]
            self.assertEqual(header[0].split(": ", 1)[0], "# source-hash")
            self.assertEqual(header[3], "# perspective: data")

    def test_full_generation_marks_the_perspective_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generate_artifacts(SCHEMA_PATH, out_dir)
            header = (out_dir / "shapes.ttl").read_text(encoding="utf-8").splitlines()[:4]
            self.assertEqual(header[3], "# perspective: all")


class GenerateCliContractTests(unittest.TestCase):
    """generate.py 默认路径契约：CLI 必须默认读取 v2 SSOT。"""

    def test_default_schema_path_is_the_v2_ssot(self):
        import generate

        self.assertEqual(generate.SCHEMA_PATH, REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json")
        self.assertEqual(generate.SCHEMA_PATH, SCHEMA_PATH)
        self.assertEqual(load_schema(generate.SCHEMA_PATH)["version"], "2.0.0")


GENERAL_RELATION_IDS = (
    "parent",
    "implements_to",
    "maps_to",
    "supports_to",
    "uses_to",
    "depends_to",
)
FINANCE_ONLY_RELATION_IDS = ("settles_to",)


class PropertyContractTests(unittest.TestCase):
    """properties.meta/data/relations 三层属性模型契约。"""

    def test_properties_meta_full_id_identity(self):
        schema = load_schema(SCHEMA_PATH)
        self.assertIs(properties_meta(schema)["id"]["identity"], True)

    def test_properties_data_amount_datatype(self):
        schema = load_schema(SCHEMA_PATH)
        self.assertEqual(properties_data(schema)["amount"]["datatype"], "xsd:decimal")

    def test_properties_relations_settles_to_reverse(self):
        schema = load_schema(SCHEMA_PATH)
        self.assertEqual(properties_relations(schema)["settles_to"]["reverse"], "settled_by")

    def test_settles_to_declares_spec_domain_and_range(self):
        spec = properties_relations(load_schema(SCHEMA_PATH))["settles_to"]
        self.assertEqual(spec["domain"], "ChargeBill")
        self.assertEqual(spec["range"], "Settlement")
        self.assertNotIn("deferral", spec)

    def test_general_relations_defer_domain_range_explicitly(self):
        relations = properties_relations(load_schema(SCHEMA_PATH))
        deferred = sorted(pid for pid in relations if pid not in FINANCE_ONLY_RELATION_IDS)
        self.assertEqual(deferred, sorted(GENERAL_RELATION_IDS))
        for pid in GENERAL_RELATION_IDS:
            spec = relations[pid]
            with self.subTest(relation=pid):
                self.assertIsNone(spec["domain"])
                self.assertIsNone(spec["range"])
                deferral = spec["deferral"]
                self.assertEqual(deferral["scope"], "domain_range")
                self.assertIsInstance(deferral["reason"], str)
                self.assertTrue(deferral["reason"])

    def _relation_variant(self, mutate):
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        mutate(data["properties"]["relations"])
        return data

    def test_relation_domain_without_range_fails(self):
        data = self._relation_variant(
            lambda relations: relations["parent"].__setitem__("domain", "Entity")
        )
        with self.assertRaises(ValueError):
            validate_schema(data)

    def test_relation_range_without_domain_fails(self):
        data = self._relation_variant(
            lambda relations: relations["parent"].__setitem__("range", "Entity")
        )
        with self.assertRaises(ValueError):
            validate_schema(data)

    def test_relation_empty_domain_range_without_deferral_fails(self):
        def mutate(relations):
            relations["parent"]["domain"] = None
            relations["parent"]["range"] = None
            relations["parent"].pop("deferral", None)

        with self.assertRaises(ValueError):
            validate_schema(self._relation_variant(mutate))

    def test_relation_deferral_requires_scope_and_reason(self):
        for deferral in ({"scope": "domain_range"}, {"reason": "待裁定"}, {}):
            with self.subTest(deferral=deferral):
                data = self._relation_variant(
                    lambda relations, value=deferral: relations["parent"].__setitem__("deferral", value)
                )
                with self.assertRaises(ValueError):
                    validate_schema(data)

    def test_relation_deferral_rejects_unknown_keys(self):
        data = self._relation_variant(
            lambda relations: relations["parent"]["deferral"].__setitem__("owner", "task-4")
        )
        with self.assertRaises(ValueError):
            validate_schema(data)

    def test_relation_deferral_with_defined_domain_range_fails(self):
        def mutate(relations):
            relations["parent"]["domain"] = "Entity"
            relations["parent"]["range"] = "Entity"

        with self.assertRaises(ValueError):
            validate_schema(self._relation_variant(mutate))

    def test_relation_domain_range_must_be_string_or_null(self):
        data = self._relation_variant(
            lambda relations: relations["parent"].__setitem__("domain", 1)
        )
        with self.assertRaises(ValueError):
            validate_schema(data)

    def test_duplicate_property_ids_across_namespaces_fail(self):
        base = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        base["properties"]["data"]["id"] = {
            "label": "重复",
            "datatype": "xsd:string",
            "required": False,
            "multiple": False,
            "enum": [],
            "default": None,
            "constraints": {},
        }
        with self.assertRaises(ValueError):
            validate_schema(base)



class AxiomGenerationTests(unittest.TestCase):
    """公理投影：派生与显式公理进入 vocabulary TBox，不新增第六图。"""

    def test_generated_vocabulary_contains_derived_axioms(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generate_artifacts(SCHEMA_PATH, out_dir)
            graph = Graph().parse(out_dir / "vocabulary.ttl", format="turtle")

        self.assertIn((AK.parent, OWL.inverseOf, AK.children), graph)
        self.assertIn((AK.parent, AK.reverse, AK.children), graph)
        self.assertIn((AK.settles_to, RDFS.domain, AK.ChargeBill), graph)
        self.assertIn((AK.settles_to, RDFS.range, AK.Settlement), graph)
        self.assertIn((AK["BSD-L1"], RDFS.subClassOf, AK.BSD), graph)

    def test_generated_vocabulary_projects_explicit_axioms(self):
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        data["axioms"] = {
            "ent-disjoint-ds": {
                "kind": "disjointWith",
                "subject": "ENT",
                "object": "DS",
                "scope": "meta",
                "source": "meta-schema",
                "rule_id": "meta.axiom.ent-disjoint-ds",
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            schema_path = tmp_path / "schema.json"
            schema_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            out_dir = tmp_path / "out"
            generate_artifacts(schema_path, out_dir)
            graph = Graph().parse(out_dir / "vocabulary.ttl", format="turtle")

        self.assertIn((AK.ENT, OWL.disjointWith, AK.DS), graph)
        node = URIRef(f"{AK}axiom/ent-disjoint-ds")
        self.assertIn((node, RDF.type, AK.Axiom), graph)
        self.assertIn((node, AK.axiomId, Literal("ent-disjoint-ds")), graph)
        self.assertIn((node, AK.kind, Literal("disjointWith")), graph)
        self.assertIn((node, AK.scope, Literal("meta")), graph)
        self.assertIn((node, AK.source, Literal("meta-schema")), graph)
        self.assertIn((node, AK.ruleId, Literal("meta.axiom.ent-disjoint-ds")), graph)

    def test_sub_property_of_is_derived_from_a_declared_relation_hierarchy(self):
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        data["properties"]["relations"]["depends_to"]["sub_property_of"] = "uses_to"

        validate_schema(data)
        derived = derive_axioms(data)

        self.assertIn(
            ("depends_to", "subPropertyOf", "uses_to"),
            {axiom.key for axiom in derived},
        )

    def test_unknown_sub_property_of_fails(self):
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        data["properties"]["relations"]["depends_to"]["sub_property_of"] = "no_such_property"

        with self.assertRaises(ValueError):
            validate_schema(data)

    def test_relation_verbs_used_by_relations_and_cardinality_must_be_declared(self):
        mutations = {
            "allowed_edges": lambda data: data["relations"]["allowed_edges"].__setitem__("ghost_verb", ["A→B"]),
            "forbidden_edges": lambda data: data["relations"]["forbidden_edges"].append(
                {"source": "SLN", "verb": "ghost_verb", "target": "SYS"}
            ),
            "cross_layer_oneside": lambda data: data["relations"]["cross_layer_oneside"].append(
                {"source": "PM", "verb": "ghost_verb", "target": "PD"}
            ),
            "cardinality": lambda data: data["cardinality"]["one_to_one"].append(
                {"source": "SLN", "verb": "ghost_verb", "target": "PL"}
            ),
        }
        for name, mutate in mutations.items():
            with self.subTest(section=name):
                data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
                mutate(data)
                with self.assertRaises(ValueError):
                    validate_schema(data)


if __name__ == "__main__":
    unittest.main()
