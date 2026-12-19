"""Locate the agent root (repo ``agent/`` or installed store) for compat shims.

The old shims assumed ``parents[4]``. That holds in the source tree
(``<repo>/agent/dev/tooling/tools/knowledge_validation``) but not in the
installed layout (``<store>/scripts/tools/knowledge_validation``). Walk up to
the nearest directory that actually contains ``modules/``.
"""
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
