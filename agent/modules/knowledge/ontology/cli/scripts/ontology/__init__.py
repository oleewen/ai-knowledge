"""Compatibility package for domain-owned ontology modules."""
from pathlib import Path
import sys

_agent = (next((p for p in Path(__file__).resolve().parents if (p / 'agent' / 'modules').is_dir()), Path(__file__).resolve().parents[min(4, len(Path(__file__).resolve().parents)-1)]))
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))
