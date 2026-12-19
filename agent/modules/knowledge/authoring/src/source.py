"""Compatibility re-export: source classification lives in authoring/governance."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.authoring.authoring.governance import (  # noqa: F401
    classify_source,
)

__all__ = ["classify_source"]
