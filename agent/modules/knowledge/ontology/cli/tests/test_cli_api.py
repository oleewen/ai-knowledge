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


if __name__ == "__main__":
    unittest.main()
