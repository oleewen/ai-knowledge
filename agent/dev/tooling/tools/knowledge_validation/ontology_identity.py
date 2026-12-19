"""Compatibility re-export; identity path rules belong to knowledge/instance/document."""
from ._domain import ensure_agent_root

ensure_agent_root()
from modules.knowledge.instance.document import identity_paths as _impl  # noqa: E402

globals().update({name: value for name, value in vars(_impl).items() if not name.startswith("__")})
