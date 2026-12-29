#!/usr/bin/env python3
"""Thin kn-ontology orchestration over the Ontology CLI surface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.ontology import cli  # noqa: E402

QUERY_COMMANDS = {"search", "entity", "neighbors", "path", "stats", "sparql"}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["chapters"]:
        from modules.knowledge.authoring.production.build import chapters
        return chapters.main(argv[1:], ("validate", "query", "export"))
    parser = argparse.ArgumentParser(prog="kn-ontology", add_help=False)
    parser.add_argument("command")
    parser.add_argument("--db-path")
    known, _ = parser.parse_known_args(argv)
    try:
        capabilities = cli.required_capabilities(known.command) if known.command in cli.COMMANDS else ()
        if known.command in QUERY_COMMANDS and known.db_path:
            gap = cli.query_index_gap(known.db_path)
            if gap["status"] == "NOT_FOUND":
                gap["capabilities"] = list(capabilities)
                gap["persist"] = False
                print(json.dumps(gap, ensure_ascii=False, sort_keys=True))
                return 1
        if known.command == "validate":
            # Validation is read-only and does not grant persist permission.
            pass
        return cli.main(argv)
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
