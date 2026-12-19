"""Compatibility re-export; document helpers belong to knowledge/instance/document."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

module = __import__("modules.knowledge.instance.document.markdown", fromlist=["*"])
_preserve = {name: value for name, value in vars(module).items() if not name.startswith("__")}
globals().update(_preserve)
