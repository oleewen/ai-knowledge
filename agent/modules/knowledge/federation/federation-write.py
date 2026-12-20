#!/usr/bin/env python3
"""Run the public federation CLI from a source or installed module tree."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from modules.knowledge.federation.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
