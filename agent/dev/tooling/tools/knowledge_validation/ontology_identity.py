"""Compatibility re-export; identity path rules belong to knowledge/instance/document."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.instance.document import identity_paths as _impl

globals().update({name: value for name, value in vars(_impl).items() if not name.startswith("__")})
