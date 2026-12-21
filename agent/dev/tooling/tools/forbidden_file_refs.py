#!/usr/bin/env python3
"""Compatibility entry for the session reference scanner."""
import os
from pathlib import Path
import sys

tools = Path(__file__).resolve().parent
scripts = tools.parent
if scripts.name == "tooling":
    scripts = tools.parents[2] / "modules/core/foundation/scripts"
entry = scripts / "lib/forbidden_file_refs.py"
if not entry.is_file():
    print(f"[ERROR] missing required export: {entry}", file=sys.stderr)
    sys.exit(2)
os.execv(sys.executable, [sys.executable, str(entry), *sys.argv[1:]])
