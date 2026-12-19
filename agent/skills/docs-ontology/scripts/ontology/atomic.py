"""Compatibility import for modules.knowledge.ontology.storage.atomic."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("modules.knowledge.ontology.storage.atomic")
