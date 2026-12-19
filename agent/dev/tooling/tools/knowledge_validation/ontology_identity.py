"""Compatibility re-export; identity path rules belong to knowledge/instance/document."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.instance.document.identity_paths import *  # noqa: F401,F403
