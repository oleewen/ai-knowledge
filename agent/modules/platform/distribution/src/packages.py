"""Compatibility loader: candidate/solver logic lives in catalog + resolution.

Kept as an importable module named ``packages`` because install planning,
upgrade planning and the installer still do ``from packages import ...``.
Executing the domain resolution module into this namespace preserves the
historical names (``resolve_packages``, ``_resolved_packages``,
``_parse_version``, ``PackageResolveError``).
"""
import sys
from pathlib import Path as _Path

_agent = _Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.platform.distribution import resolution as _resolution  # noqa: E402

globals().update({name: value for name, value in vars(_resolution).items() if not name.startswith("__")})

# Historical private aliases used by install_plan/upgrade.
_parse_version = _resolution.parse_version
_resolved_packages = _resolution.resolved_packages
_load_tree = _resolution.load_tree
_load_lock = _resolution.load_lock
_catalog = _resolution.build_catalog
_install_order = _resolution.install_order
_reuse_lock = _resolution.reuse_lock
_solve = _resolution.solve
_parse_requests = _resolution.parse_requests
_resolve_assignment = _resolution.resolve_assignment
_unique = _resolution.unique
_matches = _resolution.matches
_satisfies = _resolution.satisfies
_selected_record = _resolution.selected_record
