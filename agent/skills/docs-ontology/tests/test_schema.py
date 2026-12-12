"""Schema SSOT contract tests."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_PATH = REPO_ROOT / "agent/ontology/schema.json"
META_SCHEMA_PATH = REPO_ROOT / "agent/ontology/schema.schema.json"
LEGACY_SCHEMA_PATH = REPO_ROOT / "agent/semantics/ontology/schema.json"
LEGACY_SCHEMA_FILES = (
    REPO_ROOT / "agent/semantics/governance/glossary.md",
    REPO_ROOT / "agent/semantics/schema/relations.md",
    REPO_ROOT / "agent/semantics/governance/governance.md",
    REPO_ROOT / "agent/semantics/schema/perspective-meta.md",
)
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.schema import (  # noqa: E402
    load_legacy_schema,
    load_schema,
    validate_legacy_schema,
    validate_timestamp,
)
from support import assert_json_schema  # noqa: E402


class SchemaContractTests(unittest.TestCase):
    def test_schema_v2_top_level_contract(self):
        schema = load_schema(SCHEMA_PATH)
        required = {"properties", "behaviors", "axioms"}
        self.assertTrue(required.issubset(set(schema)))
        self.assertEqual(schema["schema_version"], "2.0.0")
        self.assertEqual(set(schema["properties"]), {"meta", "data", "relations"})
        self.assertNotIn("verbs", schema["properties"])
        self.assertEqual(schema["graphs"], {
            "meta": "urn:ai-knowledge:graph:meta",
            "domain": "urn:ai-knowledge:graph:domain",
            "asserted": "urn:ai-knowledge:graph:asserted",
            "inferred": "urn:ai-knowledge:graph:inferred",
            "federation": "urn:ai-knowledge:graph:federation",
        })

    def test_legacy_schema_top_level_contract(self):
        schema = load_legacy_schema(LEGACY_SCHEMA_PATH)
        required = {
            "schema_version",
            "namespace",
            "graphs",
            "classes",
            "properties",
            "relations",
            "cardinality",
            "profiles",
            "build",
        }
        self.assertTrue(required.issubset(set(schema)))
        self.assertEqual(schema["schema_version"], "1.0.0")
        self.assertEqual(schema["graphs"], {
            "ontology": "urn:ai-knowledge:graph:ontology",
            "asserted": "urn:ai-knowledge:graph:asserted",
            "inferred": "urn:ai-knowledge:graph:inferred",
            "federation": "urn:ai-knowledge:graph:federation",
        })
        metadata_fields = schema["profiles"]["entity"]["metadata_fields"]
        self.assertEqual(
            {name for name, spec in metadata_fields.items() if spec.get("required") is True},
            {"full_id", "type", "title", "description", "timestamp", "hierarchy"},
        )
        validate_legacy_schema(dict(schema))

    def test_load_schema_rejects_legacy_schema(self):
        with self.assertRaises(ValueError):
            load_schema(LEGACY_SCHEMA_PATH)

    def test_schema_conforms_to_meta_schema(self):
        schema = dict(load_schema(SCHEMA_PATH))
        meta = json.loads(META_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(meta["$schema"], "https://json-schema.org/draft/2020-12/schema")
        assert_json_schema(schema, meta, meta)

    def _schema_variant(self, tmp: Path, name: str, mutate) -> Path:
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        mutate(data)
        path = tmp / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def test_load_schema_rejects_invalid_graph_iri(self):
        for graph_name in ("meta", "domain", "asserted", "inferred", "federation"):
            def mutate(data, name=graph_name):
                data["graphs"][name] = f"urn:wrong:{name}"
            with self.subTest(graph=graph_name), tempfile.TemporaryDirectory() as tmp:
                path = self._schema_variant(Path(tmp), "schema.json", mutate)
                with self.assertRaises(ValueError):
                    load_schema(path)

    def test_load_schema_rejects_invalid_hash_algorithms(self):
        mutations = {
            "source_hash_algorithm": lambda data: data["build"].__setitem__("source_hash_algorithm", "sha1"),
            "build_id_algorithm": lambda data: data["build"]["build_id"].__setitem__("algorithm", "sha1"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                path = self._schema_variant(Path(tmp), "schema.json", mutate)
                with self.assertRaises(ValueError):
                    load_schema(path)

    def test_load_schema_rejects_nested_additional_properties(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(data):
                data["classes"]["types"][0]["unexpected"] = True
            path = self._schema_variant(Path(tmp), "schema.json", mutate)
            with self.assertRaises(ValueError):
                load_schema(path)

    def test_load_schema_rejects_invalid_build_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(data):
                data["build"]["metadata"] = ["source_hash", "build_id"]
            path = self._schema_variant(Path(tmp), "schema.json", mutate)
            with self.assertRaises(ValueError):
                load_schema(path)

    def test_load_schema_rejects_additional_properties(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(data):
                data["unexpected"] = True
            path = self._schema_variant(Path(tmp), "schema.json", mutate)
            with self.assertRaises(ValueError):
                load_schema(path)

    def test_naive_timestamp_is_rejected(self):
        validate_timestamp("2026-12-10T10:00:00Z")
        validate_timestamp("2026-12-10T10:00:00+08:00")
        with self.assertRaises(ValueError):
            validate_timestamp("2026-12-10T10:00:00")
        with self.assertRaises(ValueError):
            validate_timestamp("2026-12-10")

    def test_bsd_hierarchies_are_concrete(self):
        schema = load_schema(SCHEMA_PATH)
        bsd = next(item for item in schema["classes"]["types"] if item["hierarchy"] == "BSD")
        self.assertTrue(bsd["abstract"])
        self.assertEqual(
            [f"BSD-L{item['level']}" for item in bsd["levels"]],
            ["BSD-L1", "BSD-L2", "BSD-L3"],
        )
        profile_hierarchies = set(schema["profiles"]["entity"]["fields"])
        self.assertTrue({"BSD-L1", "BSD-L2", "BSD-L3"}.issubset(profile_hierarchies))
        self.assertNotIn("BSD", profile_hierarchies)

    def test_legacy_schema_blocks_are_absent(self):
        for path in LEGACY_SCHEMA_FILES:
            self.assertIsNone(
                re.search(r"<!--\s*ai-knowledge:schema:[^>]+-->", path.read_text(encoding="utf-8")),
                str(path),
            )


if __name__ == "__main__":
    unittest.main()
