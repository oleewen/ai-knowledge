"""Compatibility import for modules.knowledge.ontology.engine.migrate_schema."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("modules.knowledge.ontology.engine.migrate_schema")
