#!/usr/bin/env python3
"""Compatibility entry: completion anchor logic lives in knowledge/indexing/scanning."""
from __future__ import annotations

import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[3]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))


def _load_body_regions():
    from modules.core.foundation.common.markdown import body_regions

    return body_regions


from modules.knowledge.indexing import scanning as _scanning  # noqa: E402
from modules.knowledge.indexing.scanning import (  # noqa: E402
    ANCHOR_FMT,
    RE_HTML_MS,
    append_block,
    atomic_write,
    body_regions,
    display_time,
    positive_ms,
    read_baseline_ms,
    read_guide,
    unfenced_matches,
    write_anchor,
)

if __name__ == "__main__":
    raise SystemExit(_scanning.main())
