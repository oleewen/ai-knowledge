"""Compatibility loader: release planning lives in distribution/publishing."""
import sys
from pathlib import Path as _Path

_agent = _Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.platform.distribution import publishing as _publishing  # noqa: E402

globals().update({name: value for name, value in vars(_publishing).items() if not name.startswith("__")})

__all__ = ["PackageResolveError", "release_plan"]
