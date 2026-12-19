#!/usr/bin/env python3
"""Compatibility entry: entity navigation lives in knowledge/indexing/navigation.

Kept as a thin shim so existing callers and tests keep the same names and the
``_repo_root``/``_bundle_root`` patch points.
"""
from __future__ import annotations

import sys
from pathlib import Path

_agent = Path(__file__).resolve().parents[3]
if str(_agent) not in sys.path:
    sys.path.insert(0, str(_agent))
# Preserve the legacy side effect: downstream docs-build validators rely on
# this module putting the dev tooling directory on sys.path.
_tools = _agent / "dev" / "tooling" / "tools"
if not _tools.is_dir():
    _tools = _agent / "scripts" / "tools"
if str(_tools) not in sys.path:
    sys.path.insert(0, str(_tools))

from modules.knowledge.indexing import navigation as _nav  # noqa: E402

ENTITY_BEGIN = _nav.ENTITY_BEGIN
ENTITY_END = _nav.ENTITY_END
ENTITY_BEGIN_LEGACY = _nav.ENTITY_BEGIN_LEGACY
ENTITY_END_LEGACY = _nav.ENTITY_END_LEGACY
chapter_four_bounds = _nav.chapter_four_bounds
entity_block_span = _nav.entity_block_span
load_entity_navigation_rows = _nav.load_entity_navigation_rows
markdown_body = _nav.markdown_body
patch_index_guide = _nav.patch_index_guide
render_entity_index_block = _nav.render_entity_index_block
render_knowledge_index = _nav.render_knowledge_index
update_block = _nav.update_block
_bundle_root = _nav._bundle_root
_repo_root = _nav._repo_root


def main(argv=None) -> int:
    return _nav.main(argv, repo_resolver=_repo_root)


if __name__ == "__main__":
    raise SystemExit(main())
