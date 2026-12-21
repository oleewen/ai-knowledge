"""Compatibility re-export: federation topology lives in knowledge/federation."""
from ._domain import ensure_agent_root

ensure_agent_root()
from modules.knowledge.federation.topology import *  # noqa: E402,F401,F403
