#!/usr/bin/env python3
"""Unified docs-ontology command entrypoint, including bounded local SPARQL."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ontology.cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
