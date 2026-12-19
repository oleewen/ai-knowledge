"""Legacy entrypoint: domain plans plus dev-only evidence blockers.

The planning logic lives in ``modules.knowledge.federation.plans``. Active
evidence records are a dev-tooling concern, so the legacy shim injects
``knowledge_validation.evidence.blockers`` as the ``extra_blockers`` hook.
"""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.federation import plans as _plans  # noqa: E402


def _evidence_blockers(root, ids, snapshot):
    try:
        from knowledge_validation.evidence import blockers
    except ImportError:
        return []
    return blockers(root, ids, snapshot)


def dependency_plan(source, target, repository, ids, **kwargs):
    kwargs.setdefault("extra_blockers", _evidence_blockers)
    return _plans.dependency_plan(source, target, repository, ids, **kwargs)


def __getattr__(name):
    return getattr(_plans, name)
