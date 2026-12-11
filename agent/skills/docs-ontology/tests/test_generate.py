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

from rdflib import Graph, Namespace
from rdflib.namespace import RDF

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_PATH = REPO_ROOT / "agent/semantics/ontology/schema.json"
FIXTURES_DIR = TESTS_DIR / "fixtures/legacy-artifacts"
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.schema import generate_artifacts  # noqa: E402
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
                "full_id": "VC-A",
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
            for name in ("vocabulary.ttl", "shapes.ttl"):
                self.assertEqual(
                    _core_graph(out_dir / name),
                    _core_graph(FIXTURES_DIR / name),
                    name,
                )

    def test_schema_hash_change_requires_new_build_id(self):
        original = SCHEMA_PATH.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            schema_a = tmp_path / "schema-a.json"
            schema_b = tmp_path / "schema-b.json"
            schema_a.write_text(original, encoding="utf-8")
            changed = json.loads(original)
            changed["schema_version"] = "1.0.1"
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

            ontology_root = root / "agent/semantics/ontology"
            ontology_root.mkdir(parents=True)
            for name in ("schema.json", "schema.schema.json"):
                shutil.copy2(REPO_ROOT / "agent/semantics/ontology" / name, ontology_root / name)
            ttl_dir = root / "agent/semantics/schema/ontology"
            ttl_dir.mkdir(parents=True)

            result = subprocess.run(
                [sys.executable, "-B", str(skill_scripts / "generate.py"), "--perspective", "data"],
                cwd=str(root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            self.assertEqual(sorted(item.name for item in ttl_dir.iterdir()), ["shapes.ttl", "vocabulary.ttl"])
            self.assertTrue((ontology_root / "profile.schema.json").is_file())
            self.assertTrue((ontology_root / "capabilities.json").is_file())
            self.assertEqual(
                [item.name for item in (root / "agent/semantics").iterdir() if item.name.startswith("ontology-generate-")],
                [],
            )

            header = (ttl_dir / "shapes.ttl").read_text(encoding="utf-8").splitlines()[:4]
            self.assertEqual(header[0].split(": ", 1)[0], "# source-hash")
            self.assertEqual(header[3], "# perspective: data")

    def test_full_generation_marks_the_perspective_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            generate_artifacts(SCHEMA_PATH, out_dir)
            header = (out_dir / "shapes.ttl").read_text(encoding="utf-8").splitlines()[:4]
            self.assertEqual(header[3], "# perspective: all")


if __name__ == "__main__":
    unittest.main()
