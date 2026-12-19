"""Meta/domain ontology layout loaders: path resolution and missing-file semantics."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology import cli as cli_module  # noqa: E402
from ontology.errors import ConfigError  # noqa: E402
from ontology.schema import (  # noqa: E402
    domain_schema_report,
    load_domain_schema,
    load_meta_schema,
    load_schema,
)
from ontology.status import ValidationStatus  # noqa: E402

META_SCHEMA_PATH = (
    REPO_ROOT / "agent" / "modules" / "knowledge" / "ontology" / "model" / "schemas" / "schema.json"
)
META_JSON_SCHEMA_PATH = (
    REPO_ROOT
    / "agent"
    / "modules"
    / "knowledge"
    / "ontology"
    / "model"
    / "schemas"
    / "schema.schema.json"
)
TEMPLATE_PATH = (
    REPO_ROOT
    / "agent"
    / "modules"
    / "knowledge"
    / "ontology"
    / "model"
    / "templates"
    / "schema-template.json"
)


def _domain_document(repo_dir: str = "test-repo") -> dict:
    """Return a minimal ``extends`` domain document matching schema-template.json."""
    return {
        "version": "2.0.0",
        "ontology_id": f"ai-knowledge/domain/{repo_dir}",
        "namespace": f"urn:ai-knowledge:domain:{repo_dir}:",
        "extends": {
            "id": "ai-knowledge/meta-ontology",
            "version": "2.0.0",
            "sha256": "0" * 64,
        },
        "classes": {},
        "properties": {"meta": {}, "data": {}, "relations": {}},
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {},
        "axioms": {},
        "build": {},
    }


class DomainSchemaLayoutTests(unittest.TestCase):
    def test_meta_schema_path_resolves_to_agent_tree(self):
        schema = load_meta_schema(REPO_ROOT, "agent")
        self.assertEqual(schema.path, META_SCHEMA_PATH)
        self.assertEqual(schema["version"], "2.0.0")

    def test_domain_schema_path_resolves_to_doc_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc_dir = Path(tmp)
            expected = doc_dir / "ontology" / "schema.json"
            expected.parent.mkdir(parents=True)
            expected.write_text(
                json.dumps(_domain_document(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            schema = load_domain_schema(doc_dir)
            self.assertIsNotNone(schema)
            self.assertEqual(schema.path, expected)
            self.assertEqual(schema["ontology_id"], "ai-knowledge/domain/test-repo")

    def test_missing_domain_schema_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(load_domain_schema(Path(tmp)))

    def test_missing_meta_schema_raises_config_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ConfigError) as ctx:
                load_meta_schema(Path(tmp), "agent")
            self.assertIn("meta ontology schema", str(ctx.exception))

    def test_template_exists_and_parses(self):
        self.assertTrue(TEMPLATE_PATH.is_file())
        data = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        self.assertEqual(data["version"], "2.0.0")
        self.assertEqual(data["extends"]["id"], "ai-knowledge/meta-ontology")
        self.assertEqual(data["extends"]["version"], "2.0.0")

    # Finding 1: meta ontology identity + extends contract.
    def test_meta_schema_declares_identity_and_extends(self):
        schema = load_meta_schema(REPO_ROOT, "agent")
        self.assertEqual(schema["ontology_id"], "ai-knowledge/meta-ontology")
        self.assertIsNone(schema["extends"])
        self.assertIsInstance(schema["constraints"], dict)

    def test_load_schema_rejects_meta_schema_without_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(META_SCHEMA_PATH.read_text(encoding="utf-8"))
            del data["ontology_id"]
            path = Path(tmp) / "schema.json"
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_schema(path)

    # Finding 2: missing domain schema -> NOT_RUN / exit 2 / schema init guidance.
    def test_missing_domain_schema_reports_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = domain_schema_report(Path(tmp))
            self.assertEqual(report.status, ValidationStatus.NOT_RUN)
            self.assertEqual(report.exit_code, 2)
            self.assertIn("schema init", " ".join(report.messages))

    # Finding 3: missing meta schema -> config error -> exit 3 (not 1/2).
    def test_config_error_maps_to_exit_3(self):
        from modules.knowledge.ontology import cli as domain_cli

        with mock.patch.object(
            domain_cli,
            "_execute_command",
            side_effect=ConfigError("meta ontology schema not found: /missing/schema.json"),
        ):
            code = cli_module.main(["validate"])
            self.assertEqual(code, 3)
            self.assertNotIn(code, (1, 2))

    # Finding 4: agent_dir must be a single relative path component.
    def test_agent_dir_rejects_invalid_components(self):
        invalid = ("", ".", "..", "a/b", "a\\b", "/abs", "a/../b", "../a")
        for agent_dir in invalid:
            with self.subTest(agent_dir=agent_dir), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ConfigError):
                    load_meta_schema(Path(tmp), agent_dir)


    # Finding 2 (fix round 2): missing domain schema wired into the real validate CLI path.
    def test_validate_cli_reports_not_run_for_missing_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc_dir = Path(tmp) / "docs"
            doc_dir.mkdir(parents=True)
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cli_module.main(["validate", "--docs-dir", str(doc_dir), "--json"])
            self.assertEqual(code, 2, stderr.getvalue())
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["status"], "NOT_RUN")
            self.assertIn("schema init", json.dumps(payload))

    def test_validate_cli_reports_config_error_for_missing_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc_dir = root / "docs"
            (doc_dir / "ontology").mkdir(parents=True)
            (doc_dir / "ontology" / "schema.json").write_text(
                json.dumps(_domain_document(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            missing_meta = root / "missing-meta.json"
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cli_module.main([
                    "validate",
                    "--docs-dir",
                    str(doc_dir),
                    "--schema",
                    str(missing_meta),
                    "--json",
                ])
            self.assertEqual(code, 3)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("meta ontology schema not found", stderr.getvalue())

    def test_default_schema_path_targets_v2_meta_ontology(self):
        from ontology.cli import _config, build_parser

        args = build_parser().parse_args(["validate", "--docs-dir", "/tmp/docs"])
        self.assertEqual(_config(args)["schema_path"], META_SCHEMA_PATH)

    def test_meta_config_error_precedes_missing_domain_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc_dir = root / "docs"
            doc_dir.mkdir(parents=True)
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cli_module.main([
                    "validate",
                    "--docs-dir",
                    str(doc_dir),
                    "--schema",
                    str(root / "missing-meta.json"),
                    "--json",
                ])
            self.assertEqual(code, 3)
            self.assertIn("meta ontology schema not found", stderr.getvalue())

    def test_build_cli_reports_not_run_for_missing_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc_dir = Path(tmp) / "docs"
            doc_dir.mkdir(parents=True)
            db_path = doc_dir / ".knowledge-index" / "knowledge.sqlite3"
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cli_module.main([
                    "build",
                    "--docs-dir",
                    str(doc_dir),
                    "--schema",
                    str(META_SCHEMA_PATH),
                    "--db-path",
                    str(db_path),
                    "--json",
                ])
            self.assertEqual(code, 2, stderr.getvalue())
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["status"], "NOT_RUN")
            self.assertIn("schema init", json.dumps(payload))
            self.assertFalse(db_path.exists())

    def test_schema_init_dry_run_writes_nothing_and_yes_writes_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "docs" / "ontology" / "schema.json"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = cli_module.main([
                    "schema",
                    "init",
                    "--domain",
                    str(target),
                    "--repo-dir",
                    "schema-init-test",
                    "--dry-run",
                    "--json",
                ])
            self.assertEqual(code, 0)
            self.assertFalse(target.exists())
            self.assertTrue(json.loads(stdout.getvalue())["dry_run"])

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = cli_module.main([
                    "schema",
                    "init",
                    "--domain",
                    str(target),
                    "--repo-dir",
                    "schema-init-test",
                    "--yes",
                    "--json",
                ])
            self.assertEqual(code, 0)
            self.assertTrue(target.is_file())
            seed = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(seed["ontology_id"], "ai-knowledge/domain/schema-init-test")
            self.assertEqual(seed["extends"]["version"], "2.0.0")

    def test_schema_init_does_not_overwrite_existing_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "docs" / "ontology" / "schema.json"
            target.parent.mkdir(parents=True)
            target.write_text("keep\n", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = cli_module.main([
                    "schema",
                    "init",
                    "--domain",
                    str(target),
                    "--yes",
                ])
            self.assertEqual(code, 3)
            self.assertEqual(target.read_text(encoding="utf-8"), "keep\n")

    def test_schema_validate_meta_and_domain_report_scope_and_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            target = docs / "ontology" / "schema.json"
            target.parent.mkdir(parents=True)
            document = _domain_document()
            document["extends"]["sha256"] = __import__("hashlib").sha256(META_SCHEMA_PATH.read_bytes()).hexdigest()
            target.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            for scope in ("meta", "domain"):
                with self.subTest(scope=scope):
                    stdout = io.StringIO()
                    with redirect_stdout(stdout):
                        code = cli_module.main([
                            "schema", "validate", "--domain", str(target), "--scope", scope, "--json"
                        ])
                    self.assertEqual(code, 0, stdout.getvalue())
                    result = json.loads(stdout.getvalue())["results"][0]
                    self.assertEqual(result["scope"], scope)
                    self.assertTrue(result["schema_id"])
                    self.assertTrue(result["id"])


if __name__ == "__main__":
    unittest.main()
