#!/usr/bin/env python3
"""Forward the legacy compatibility command."""
from pathlib import Path
import runpy
import sys

tools = Path(__file__).resolve().parent
root = tools.parents[2] if tools.parent.name == "tooling" else tools.parents[1]
entry = root / "modules/platform/distribution/upgrade/upgrade-compat.py"
if not entry.is_file():
    print(f"[ERROR] missing required export: {entry}", file=sys.stderr)
    sys.exit(2)
runpy.run_path(str(entry), run_name="__main__")
