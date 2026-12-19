"""Compatibility re-export: federation topology lives in knowledge/federation.

The implementation was moved to ``modules/knowledge/federation/topology.py``
(with relation parsing / prose helpers alongside it). Importers keep working.
"""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.federation.topology import *  # noqa: F401,F403
