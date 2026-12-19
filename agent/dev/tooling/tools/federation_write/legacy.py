"""Legacy entrypoint: domain legacy planning plus dev-only evidence blockers."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.federation import plan_legacy as _legacy  # noqa: E402


def _evidence_blockers(root, ids, snapshot):
    try:
        from knowledge_validation.evidence import blockers
    except ImportError:
        return []
    return blockers(root, ids, snapshot)


def legacy_plan(args, **kwargs):
    kwargs.setdefault("extra_blockers", _evidence_blockers)
    return _legacy.legacy_plan(args, **kwargs)


def __getattr__(name):
    return getattr(_legacy, name)
