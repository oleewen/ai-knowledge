"""Compatibility shim: scoped identity lives in knowledge/instance/identity."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.instance.identity import IdentityError, identity  # noqa: F401

__all__ = ["IdentityError", "identity"]
