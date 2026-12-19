"""Compatibility re-export; federation topology now lives in knowledge/federation."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.federation.topology import (  # noqa: F401
    CHILD,
    PARENT,
    World,
    for_bundle,
    link_scalar,
    parse_entries,
    read_records,
)
