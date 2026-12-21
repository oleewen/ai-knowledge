"""Compatibility re-export; federation topology now lives in knowledge/federation."""
from ._domain import ensure_agent_root

ensure_agent_root()
from modules.knowledge.federation.topology import (  # noqa: E402,F401
    CHILD,
    PARENT,
    World,
    for_bundle,
    link_scalar,
    parse_entries,
    read_records,
)
