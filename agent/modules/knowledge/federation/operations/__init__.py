"""Public operations API: execute the federation operations implementation.

The implementation remains at ``src/operations.py`` so the legacy byte-identity
check in the federation-write shim keeps holding and existing patch points in
tests that load ``src/operations.py`` directly continue to work.

The implementation's ``from .validation import validate_result`` resolves to
this package, so we expose a lazy alias to the domain ``plan_validation``
module (lazy to avoid a plans <-> operations import cycle).
"""
import sys
import types
from pathlib import Path


class _LazyValidation(types.ModuleType):
    def __getattr__(self, name):
        from modules.knowledge.federation import plan_validation

        return getattr(plan_validation, name)


sys.modules[__name__ + ".validation"] = _LazyValidation(__name__ + ".validation")

_src = Path(__file__).resolve().parents[1] / "src" / "operations.py"
exec(compile(_src.read_text(encoding="utf-8"), str(_src), "exec"), globals())
