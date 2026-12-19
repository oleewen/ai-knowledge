"""Compatibility package for domain-owned ontology modules."""
from pathlib import Path
import sys

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))
