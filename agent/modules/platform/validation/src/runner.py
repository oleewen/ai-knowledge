"""Compatibility loader: orchestration lives in platform/validation/engine.

Kept as a standalone file loadable via ``spec_from_file_location`` by legacy
callers (core and cutover tests). Executing the domain engine module into this
namespace preserves ``run_checks``.
"""
from pathlib import Path as _Path

_engine = _Path(__file__).resolve().parents[1] / "engine" / "__init__.py"
exec(compile(_engine.read_text(encoding="utf-8"), str(_engine), "exec"), globals())
