"""Compatibility import for the public ontology trust scoring functions."""
from pathlib import Path
import sys
from importlib import import_module

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))
sys.modules[__name__] = import_module("modules.knowledge.ontology.query.trust")
