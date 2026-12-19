"""Compatibility shim: keyword-tagging domain lives in authoring/maintenance/tag.

Loaded both as an importable module and via ``spec_from_file_location`` by the
docs-tag skill script, so re-export every domain symbol into this module.
"""
from pathlib import Path
import sys

_agent = Path(__file__).resolve().parents[6]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.authoring.maintenance.tag import core as _core  # noqa: E402

globals().update({name: value for name, value in vars(_core).items() if not name.startswith("__")})
