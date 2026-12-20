"""Compatibility import for the public ontology trust scoring functions."""
import sys
from importlib import import_module

from ._domain import ensure_agent_root

ensure_agent_root()
sys.modules[__name__] = import_module("modules.knowledge.ontology.query.trust")
