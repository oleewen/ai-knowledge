#!/usr/bin/env python3
"""Compatibility spelling for the sole publishing command."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("publish.py")), run_name="__main__")
