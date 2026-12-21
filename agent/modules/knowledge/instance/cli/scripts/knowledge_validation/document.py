"""Compatibility re-export; document helpers belong to knowledge/instance/document."""
from ._domain import ensure_agent_root

ensure_agent_root()
module = __import__("modules.knowledge.instance.document.markdown", fromlist=["*"])
_preserve = {name: value for name, value in vars(module).items() if not name.startswith("__")}
globals().update(_preserve)
