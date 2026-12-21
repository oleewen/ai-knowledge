#!/usr/bin/env python3
"""Compatibility entry for repository scenarios."""
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    runner = Path(__file__).resolve().parents[2] / "evaluation/run.py"
    os.execv(sys.executable, [sys.executable, "-B", str(runner), "--scenarios", *sys.argv[1:]])
