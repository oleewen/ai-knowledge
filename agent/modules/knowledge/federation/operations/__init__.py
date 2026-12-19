"""Public operations API: execute the federation operations implementation.

The implementation remains at ``src/operations.py`` so the legacy byte-identity
check in the federation-write shim keeps holding and existing patch points in
tests that load ``src/operations.py`` directly continue to work.
"""
from pathlib import Path

_src = Path(__file__).resolve().parents[1] / "src" / "operations.py"
exec(compile(_src.read_text(encoding="utf-8"), str(_src), "exec"), globals())
