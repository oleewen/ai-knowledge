"""Compatibility re-export; the Catalog belongs to knowledge/instance/identity."""
from ._domain import ensure_agent_root

ensure_agent_root()
from modules.knowledge.instance.identity import Catalog  # noqa: E402,F401
