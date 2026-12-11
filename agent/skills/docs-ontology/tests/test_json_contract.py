"""Stable JSON envelope and entity field ordering contracts."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from ontology.formatting import emit_json  # noqa: E402
from ontology.query import entity, neighbors, path  # noqa: E402
from test_query import create_query_database, query_config  # noqa: E402


class JsonContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "knowledge").mkdir(parents=True)
        self.db_path = create_query_database(self.root)
        self.config = query_config(self.root, self.db_path)

    def tearDown(self):
        self.temp.cleanup()

    def test_top_level_keys_are_stable(self):
        result = entity(self.config, "APP-A/MS-A/API-A")
        first = emit_json(result)
        second = emit_json(result)
        payload = json.loads(first)

        self.assertEqual(first, second)
        self.assertEqual(list(payload), ["status", "command", "query", "results", "coverage", "errors"])
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["command"], "entity")

        sections = payload["results"][0]["sections"]
        self.assertEqual([item["line_start"] for item in sections], sorted(item["line_start"] for item in sections))
        provenance = payload["results"][0]["provenance"]
        self.assertEqual(provenance, sorted(provenance, key=lambda item: (item["path"], item["line_start"], item["source_id"])))

    def test_build_and_validate_results_use_same_envelope(self):
        from ontology.pipeline import BuildResult
        from ontology.status import ValidationReport, ValidationStatus

        report = ValidationReport(ValidationStatus.PASS, ("ok",))
        validate_payload = json.loads(emit_json(report))
        self.assertEqual(list(validate_payload), ["status", "command", "query", "results", "coverage", "errors"])
        self.assertEqual(validate_payload["command"], "validate")
        self.assertEqual(validate_payload["status"], "PASS")

        build = BuildResult(
            ValidationStatus.PASS,
            self.db_path,
            "build-1",
            "a" * 64,
            "b" * 64,
            None,
            None,
            report,
            12,
        )
        build_payload = json.loads(emit_json(build))
        self.assertEqual(list(build_payload), ["status", "command", "query", "results", "coverage", "errors"])
        self.assertEqual(build_payload["command"], "build")
        self.assertEqual(build_payload["results"][0]["quad_count"], 12)

    def test_neighbor_and_path_payloads_include_edges_and_constraints(self):
        neighbor_payload = json.loads(emit_json(neighbors(
            self.config,
            "APP-A/MS-A/API-A",
            depth=2,
            direction="out",
        )))
        neighbor_result = neighbor_payload["results"][0]
        self.assertEqual(neighbor_result["depth"], 2)
        self.assertEqual(neighbor_result["direction"], "out")
        self.assertTrue(neighbor_result["edges"])
        self.assertTrue(all(edge["direction"] for edge in neighbor_result["edges"]))
        self.assertTrue(all("provenance" in edge for edge in neighbor_result["edges"]))

        path_payload = json.loads(emit_json(path(
            self.config,
            "APP-A/MS-A/API-A",
            "APP-A/MS-A/API-C",
            max_depth=2,
        )))
        path_result = path_payload["results"][0]
        self.assertTrue(path_result["found"])
        self.assertTrue(path_result["forward"])
        self.assertTrue(path_result["cycle_safe"])
        self.assertEqual(path_result["max_depth"], 2)
        self.assertEqual(path_result["path"], [
            "APP-A/MS-A/API-A",
            "APP-A/MS-A/API-B",
            "APP-A/MS-A/API-C",
        ])
        self.assertEqual(len(path_result["edges"]), 2)
        self.assertTrue(all(edge["direction"] == "out" for edge in path_result["edges"]))

    def test_entity_payload_includes_path_section_full_id_and_provenance(self):
        payload = json.loads(emit_json(entity(self.config, "APP-A/MS-A/API-A")))
        item = payload["results"][0]

        self.assertEqual(item["path"], "docs/knowledge/application/APP-A/MS-A/API-A.md")
        self.assertEqual(item["full_id"], "APP-A/MS-A/API-A")
        self.assertIn("line_start", item)
        self.assertIn("line_end", item)
        self.assertIn("title_path", item)
        self.assertGreaterEqual(len(item["sections"]), 2)
        self.assertTrue(item["provenance"])
        self.assertIn("trust", item)


if __name__ == "__main__":
    unittest.main()
