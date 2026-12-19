"""Compatibility re-export: production lifecycle lives in authoring packages."""
import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[4]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))

from modules.knowledge.authoring.authoring.handoff import (  # noqa: F401
    ProductionError,
    close_pending_sync,
    pending_fields_for_entity,
    publish_blockers,
    register_pending_sync,
    validate_publication,
)
from modules.knowledge.authoring.production.build import (  # noqa: F401
    build_from_archived_chapter,
)
