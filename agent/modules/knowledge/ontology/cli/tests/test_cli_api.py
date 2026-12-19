"""CLI package standalone tests: command surface and parse behavior."""
from __future__ import annotations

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
        for command in cli.COMMANDS:
            self.assertIn(command, ("schema", "build", "validate", "search", "entity", "neighbors", "path", "stats", "sparql"))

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


if __name__ == "__main__":
    unittest.main()
