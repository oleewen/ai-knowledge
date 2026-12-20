#!/usr/bin/env python3
"""Forward the legacy FUNCTION CLI to the public sdx/architecture labels export."""
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    tools = Path(__file__).resolve().parent
    home = tools.parents[2] if tools.parent.name == "tooling" else tools.parents[1]
    entry = home / "modules/sdx/architecture/labels.py"
    if not entry.is_file():
        print(f"[ERROR] 缺少 FUNCTION 标签派生工具: {entry}", file=sys.stderr)
        sys.exit(2)
    os.environ["PYTHONPATH"] = str(home)
    os.execv(sys.executable, [sys.executable, "-B", str(entry), *sys.argv[1:]])
