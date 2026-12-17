"""Unified CLI command surface, exit codes and JSON routing."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
for path in (str(SCRIPTS_DIR), str(TESTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.cli import main  # noqa: E402
from ontology.status import ValidationReport, ValidationStatus  # noqa: E402
from test_query import _quad, _section, create_query_database  # noqa: E402


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.docs = self.root / "docs"
        (self.docs / "knowledge").mkdir(parents=True)
        self.db_path = create_query_database(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_help_lists_all_commands(self):
        code, stdout, stderr = _run(["--help"])

        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        for command in ("build", "validate", "search", "entity", "neighbors", "path", "stats", "sparql"):
            self.assertIn(command, stdout)

    def test_build_validate_search_entity_neighbors_path_stats(self):
        from ontology import pipeline

        build_result = mock.Mock()
        build_result.status = ValidationStatus.PASS
        build_result.db_path = self.db_path
        build_result.build_id = "build-1"
        build_result.schema_hash = "a" * 64
        build_result.source_hash = "b" * 64
        build_result.quad_count = 12
        build_result.report = ValidationReport(ValidationStatus.PASS, ("ok",))

        common = ["--docs-dir", str(self.docs), "--db-path", str(self.db_path), "--json"]
        with mock.patch.object(pipeline, "build_database", return_value=build_result), \
             mock.patch.object(pipeline, "validate_direct", return_value=ValidationReport(ValidationStatus.PASS, ("ok",))):
            commands = (
                (["build", *common], 0, "build"),
                (["validate", *common], 0, "validate"),
                (["search", "接口needle", *common], 0, "search"),
                (["entity", "APP-A/MS-A/API-A", *common], 0, "entity"),
                (["neighbors", "APP-A/MS-A/API-A", "--depth", "2", "--direction", "out", *common], 0, "neighbors"),
                (["path", "APP-A/MS-A/API-A", "APP-A/MS-A/API-C", "--depth", "2", *common], 0, "path"),
                (["stats", *common], 0, "stats"),
            )
            for argv, expected_code, command in commands:
                with self.subTest(command=command):
                    code, stdout, stderr = _run(argv)
                    self.assertEqual(code, expected_code, stderr)
                    payload = json.loads(stdout)
                    self.assertEqual(payload["command"], command)
                    self.assertEqual(list(payload), ["status", "command", "query", "results", "coverage", "errors"])

    def test_default_schema_path_targets_repository_schema(self):
        from ontology.cli import _config, build_parser

        args = build_parser().parse_args(["validate", "--docs-dir", str(self.docs)])
        config = _config(args)

        self.assertEqual(config["schema_path"], REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json")
        self.assertTrue(config["schema_path"].is_file())

    def test_neighbors_and_path_text_mode_render_structured_summaries(self):
        common = ["--docs-dir", str(self.docs), "--db-path", str(self.db_path)]

        code, stdout, stderr = _run([
            "neighbors",
            "APP-A/MS-A/API-A",
            "--depth",
            "2",
            "--direction",
            "out",
            *common,
        ])
        self.assertEqual(code, 0, stderr)
        self.assertIn("depth=2", stdout)
        self.assertIn("direction=out", stdout)
        self.assertIn("APP-A/MS-A/API-A", stdout)
        self.assertIn("APP-A/MS-A/API-C", stdout)
        self.assertIn("edge\tout\tAPP-A/MS-A/API-A\timplements_to\tAPP-A/MS-A/API-B", stdout)
        self.assertIn(
            "provenance\tout\tAPP-A/MS-A/API-A\timplements_to\tAPP-A/MS-A/API-B\t"
            "docs/knowledge/application/APP-A/MS-A/API-A.md:1-1\t",
            stdout,
        )
        self.assertIn("source_id=src-", stdout)
        self.assertIn("graph=asserted", stdout)
        self.assertIn("origin=asserted", stdout)

        code, stdout, stderr = _run([
            "path",
            "APP-A/MS-A/API-A",
            "APP-A/MS-A/API-C",
            "--depth",
            "2",
            *common,
        ])
        self.assertEqual(code, 0, stderr)
        self.assertIn("found=true", stdout)
        self.assertIn("max_depth=2", stdout)
        self.assertIn("forward=true", stdout)
        self.assertIn("cycle_safe=true", stdout)
        self.assertIn("node\tAPP-A/MS-A/API-B", stdout)
        self.assertIn("edge\tout\tAPP-A/MS-A/API-B\timplements_to\tAPP-A/MS-A/API-C", stdout)

    def test_missing_dependencies_use_facade_json_gate(self):
        script = REPO_ROOT / "agent/skills/docs-ontology/scripts/knowledge_ontology.py"
        env = dict(os.environ)
        env["PYTHONPATH"] = ""
        result = subprocess.run(
            [sys.executable, "-S", "-B", str(script), "validate", "--json"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(list(payload), ["status", "command", "query", "results", "coverage", "errors"])
        self.assertEqual(payload["status"], "NOT_RUN")
        self.assertEqual(payload["errors"][0]["code"], "DEPENDENCY_MISSING")

    def test_error_envelopes_preserve_query_arguments(self):
        missing_db = self.root / "missing.sqlite3"
        code, stdout, stderr = _run([
            "entity",
            "APP-A/MS-A/API-A",
            "--docs-dir",
            str(self.docs),
            "--db-path",
            str(missing_db),
            "--json",
        ])
        self.assertEqual(code, 1, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "NOT_FOUND")
        self.assertEqual(payload["query"]["identity"], "APP-A/MS-A/API-A")
        self.assertEqual(payload["query"]["db_path"], str(missing_db))

        corrupt_db = self.root / "corrupt.sqlite3"
        corrupt_db.write_text("not a sqlite database", encoding="utf-8")
        code, stdout, stderr = _run(["stats", "--db-path", str(corrupt_db), "--json"])
        self.assertEqual(code, 2, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "UNVERIFIED")
        self.assertEqual(payload["query"]["db_path"], str(corrupt_db))

        code, stdout, stderr = _run([
            "search",
            "接口needle",
            "--limit",
            "0",
            "--docs-dir",
            str(self.docs),
            "--db-path",
            str(self.db_path),
            "--json",
        ])
        self.assertEqual(code, 3, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "UNSUPPORTED")
        self.assertEqual(payload["query"]["text"], "接口needle")
        self.assertEqual(payload["query"]["limit"], 0)
        self.assertEqual(payload["query"]["db_path"], str(self.db_path))

    def test_query_usage_error_exit_3(self):
        code, stdout, stderr = _run([
            "neighbors",
            "APP-A/MS-A/API-A",
            "--depth",
            "4",
            "--docs-dir",
            str(self.docs),
            "--db-path",
            str(self.db_path),
            "--json",
        ])

        self.assertEqual(code, 3)
        self.assertEqual(stdout, "")
        self.assertIn("depth", stderr.lower())

    def test_query_status_exit_codes(self):
        common = ["--docs-dir", str(self.docs), "--db-path", str(self.db_path), "--json"]

        code, stdout, stderr = _run(["entity", "UNKNOWN-ID", *common])
        self.assertEqual(code, 1, stderr)
        self.assertEqual(json.loads(stdout)["status"], "NOT_FOUND")

        code, stdout, stderr = _run(["entity", "DUP-X", *common])
        self.assertEqual(code, 3, stderr)
        self.assertEqual(json.loads(stdout)["status"], "AMBIGUOUS")

        from ontology.fts import build_fts
        from ontology.graph import AK
        from ontology.model import GraphIRI
        from ontology.store import StrictStore
        from rdflib import URIRef

        section = _section("docs/knowledge/application/FED.md", "FED", "federation only\n")
        quad = _quad(
            URIRef("urn:ai-knowledge:entity:node-fed"),
            AK.federationDependency,
            URIRef("urn:ai-knowledge:federation-link:external"),
            section.as_source(),
            graph=GraphIRI.FEDERATION,
            origin="federation",
        )
        store = StrictStore(self.db_path)
        try:
            store.add_section(section)
            store.add_quad(quad)
            build_fts(store.connection, [section])
        finally:
            store.close()

        code, stdout, stderr = _run(["entity", "urn:ai-knowledge:entity:node-fed", *common])
        self.assertEqual(code, 2, stderr)
        self.assertEqual(json.loads(stdout)["status"], "UNVERIFIED")

    def test_validate_exit_codes(self):
        from ontology import pipeline

        cases = (
            (ValidationStatus.PASS, 0),
            (ValidationStatus.FAIL, 1),
            (ValidationStatus.UNVERIFIED, 2),
            (ValidationStatus.NOT_RUN, 2),
        )
        for status, expected in cases:
            with self.subTest(status=status), mock.patch.object(
                pipeline,
                "validate_direct",
                return_value=ValidationReport(status, (status.value,)),
            ):
                code, stdout, stderr = _run([
                    "validate",
                    "--docs-dir",
                    str(self.docs),
                    "--db-path",
                    str(self.db_path),
                    "--json",
                ])
                self.assertEqual(code, expected, stderr)
                self.assertEqual(json.loads(stdout)["status"], status.value)


    def test_build_rejects_an_explicit_perspective(self):
        code, stdout, stderr = _run([
            "build",
            "--docs-dir",
            str(self.docs),
            "--perspective",
            "data",
            "--db-path",
            str(self.db_path),
            "--json",
        ])
        self.assertEqual(code, 3)
        self.assertEqual(stdout, "")
        self.assertIn("build", stderr)
        self.assertIn("perspective", stderr)

    def test_build_coverage_reports_all_validated_perspectives(self):
        from ontology import pipeline

        build_result = mock.Mock()
        build_result.status = ValidationStatus.PASS
        build_result.db_path = self.db_path
        build_result.build_id = "build-1"
        build_result.schema_hash = "a" * 64
        build_result.source_hash = "b" * 64
        build_result.quad_count = 12
        build_result.report = ValidationReport(ValidationStatus.PASS, ("ok",))

        with mock.patch.object(pipeline, "build_database", return_value=build_result):
            code, stdout, stderr = _run([
                "build",
                "--docs-dir",
                str(self.docs),
                "--db-path",
                str(self.db_path),
                "--json",
            ])
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["coverage"]["perspective_scope"], "all")
        self.assertEqual(
            payload["coverage"]["perspectives"],
            ["business", "product", "application", "data", "technical"],
        )

    def test_internal_value_error_is_not_reported_as_unsupported(self):
        from ontology import query as query_module

        with mock.patch.object(query_module, "entity", side_effect=ValueError("internal invariant")):
            code, stdout, stderr = _run([
                "entity",
                "APP-A/MS-A/API-A",
                "--docs-dir",
                str(self.docs),
                "--db-path",
                str(self.db_path),
                "--json",
            ])
        self.assertEqual(code, 2, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "UNVERIFIED")
        self.assertIn("internal invariant", payload["errors"][0]["message"])

    def test_unsupported_request_stays_unsupported(self):
        from ontology.errors import UnsupportedRequestError
        from ontology import query as query_module

        with mock.patch.object(query_module, "search", side_effect=UnsupportedRequestError("limit 必须为正整数")):
            code, stdout, stderr = _run([
                "search",
                "接口needle",
                "--docs-dir",
                str(self.docs),
                "--db-path",
                str(self.db_path),
                "--json",
            ])
        self.assertEqual(code, 3, stderr)
        self.assertEqual(json.loads(stdout)["status"], "UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
