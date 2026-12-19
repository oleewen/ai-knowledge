"""Compatibility module exposing the domain blocks API when loaded by file path."""
from pathlib import Path

_source = Path(__file__).resolve().parents[1] / "blocks" / "__init__.py"
exec(compile(_source.read_text(encoding="utf-8"), str(_source), "exec"), globals())
