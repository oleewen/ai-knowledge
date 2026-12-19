"""Compatibility import for modules.knowledge.federation.plan_validation."""
import sys
from importlib import import_module
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

sys.modules[__name__] = import_module("modules.knowledge.federation.plan_validation")
