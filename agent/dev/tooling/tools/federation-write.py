#!/usr/bin/env python3
"""Delegate to the federation package in source and installed layouts."""
import os
from pathlib import Path
import sys

tools = Path(__file__).resolve().parents[0]
root = tools.parents[2] if tools.parent.name == "tooling" else tools.parents[1]
entry = root / "modules/knowledge/federation/federation-write.py"
if not entry.is_file():
    sys.exit(f"missing required export: {entry}")
os.execv(sys.executable, [sys.executable, "-B", str(entry), *sys.argv[1:]])
