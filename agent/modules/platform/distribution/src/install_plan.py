"""Compatibility loader: install planning lives in distribution/installation."""
import sys
from pathlib import Path as _Path

_agent = _Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.platform.distribution import installation as _installation  # noqa: E402

globals().update({name: value for name, value in vars(_installation).items() if not name.startswith("__")})

# Historical private aliases.
_runtime_files = _installation.runtime_files
