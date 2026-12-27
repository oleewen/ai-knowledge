"""Locate the agent root containing modules in source and installed trees."""
from __future__ import annotations

from pathlib import Path
import sys


def ensure_agent_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "modules").is_dir():
            if str(parent) not in sys.path:
                sys.path.insert(0, str(parent))
            return parent
    raise ModuleNotFoundError("modules", name="modules")
