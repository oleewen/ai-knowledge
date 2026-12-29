"""CLI package standalone tests: command surface and parse behavior."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
_AGENT = _HERE.parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.ontology import cli  # noqa: E402


class CliApiTests(unittest.TestCase):
    def test_parser_lists_all_commands(self):
        parser = cli.build_parser()
        args = parser.parse_args(["stats"])
        self.assertEqual(args.command, "stats")
        self.assertCountEqual(cli.COMMANDS, (
            "schema", "generate", "build", "validate", "search", "entity", "neighbors", "path", "stats", "sparql",
        ))
        self.assertEqual(parser.parse_args(["generate"]).command, "generate")
        self.assertEqual(cli.required_capabilities("generate"), ("model", "engine"))

    def test_build_rejects_explicit_perspective(self):
        code = cli.main(["build", "--perspective", "data"])
        self.assertEqual(code, cli.EXIT_USAGE)

    def test_unknown_command_path_help(self):
        code = cli.main(["search", "--help"])
        self.assertEqual(code, 0)

    def test_command_capability_subsets(self):
        self.assertEqual(cli.required_capabilities("validate"), ("model", "engine"))
        self.assertEqual(cli.required_capabilities("build"), ("model", "engine", "storage"))
        self.assertEqual(cli.required_capabilities("search"), ("query", "storage"))
        self.assertNotIn("engine", cli.required_capabilities("entity"))
        self.assertNotIn("storage", cli.required_capabilities("validate"))

    def test_query_missing_index_reports_gap_without_build(self):
        missing = cli.query_index_gap("/tmp/does-not-exist-knowledge.sqlite3")
        self.assertEqual(missing["status"], "NOT_FOUND")
        self.assertFalse(missing["started_build"])
        self.assertIn("gap", missing)

    def test_validate_docs_is_read_only_and_returns_status(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            knowledge = root / "knowledge"
            knowledge.mkdir()
            target = knowledge / "fact.md"
            original = "# Fact\n\nbody\n"
            target.write_text(original, encoding="utf-8")
            report = cli.validate_docs(root)
            self.assertFalse(report["writes"])
            self.assertIn("status", report)
            self.assertNotEqual(report.get("probe"), True)
            self.assertEqual(target.read_text(encoding="utf-8"), original)


    def test_docs_dir_without_domain_schema_is_not_run(self):
        """单库 --docs-dir 缺 {DOC_DIR}/ontology/schema.json 时返回 NOT_RUN（退出 2）。"""
        import contextlib
        import io
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            (docs / "knowledge" / "business").mkdir(parents=True)
            (docs / "knowledge" / "business" / "VC-A.md").write_text("# VC\n", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["validate", "--docs-dir", str(docs), "--json"])
            payload = json.loads(out.getvalue())
            self.assertEqual(code, 2)
            self.assertEqual(payload["status"], "NOT_RUN")

    def test_docs_dir_with_domain_schema_passes_domain_gate(self):
        """存在 {DOC_DIR}/ontology/schema.json 时不再报 domain schema 缺失。"""
        import contextlib
        import hashlib
        import io
        import json
        import tempfile

        meta_path = _AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sha = hashlib.sha256(meta_path.read_bytes()).hexdigest()
        document = {
            "version": "2.0.0", "ontology_id": "ai-knowledge/domain/test-repo",
            "namespace": "urn:ai-knowledge:domain:test-repo:",
            "extends": {"id": meta["ontology_id"], "version": meta["version"], "sha256": sha},
            "classes": {
                "ChargeBill": {"hierarchy": "ENT", "subClassOf": "meta:ENT", "label": "收费单"},
            },
            "properties": {"meta": {}, "data": {}, "relations": {}},
            "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
            "behaviors": {}, "axioms": {}, "build": {},
        }
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            (docs / "knowledge" / "data").mkdir(parents=True)
            (docs / "ontology").mkdir(parents=True)
            (docs / "ontology" / "schema.json").write_text(
                json.dumps(document, ensure_ascii=False), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["validate", "--docs-dir", str(docs), "--json"])
            payload = json.loads(out.getvalue())
            text = json.dumps(payload, ensure_ascii=False)
            self.assertNotIn("domain schema not found", text)


if __name__ == "__main__":
    unittest.main()
