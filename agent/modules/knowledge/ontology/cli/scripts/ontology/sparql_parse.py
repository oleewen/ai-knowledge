"""Compatibility import for the public ontology query implementation."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("modules.knowledge.ontology.query.sparql_parse")
