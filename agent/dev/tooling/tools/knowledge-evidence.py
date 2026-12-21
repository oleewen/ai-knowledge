#!/usr/bin/env python3
"""Forward the legacy Python command."""
import os
from pathlib import Path
import sys

tools = Path(__file__).resolve().parent
root = tools.parents[2 if tools.parent.name == 'tooling' else 1]
entry = root / 'modules/knowledge/instance/cli/scripts/knowledge-evidence.py'
if not entry.is_file():
    sys.exit(f'missing required export: {entry}')
os.execv(sys.executable, [sys.executable, '-B', str(entry), *sys.argv[1:]])
