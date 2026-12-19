"""Compatibility import for modules.knowledge.ontology.cli."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("modules.knowledge.ontology.cli")
