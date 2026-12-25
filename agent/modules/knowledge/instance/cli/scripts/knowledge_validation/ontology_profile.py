"""旧命令的 Profile 入口。读写统一经过模型契约，安装校验读取本地 schema。"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from modules.knowledge.ontology.model.profile import (
    OntologyProfile, parse_ontology_profile, render_ontology_profile, _scoped_prefixes,
)

__all__ = ["OntologyProfile", "parse_ontology_profile", "render_ontology_profile"]


def _discover_agent_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__)).resolve().parent
    markers = (
        "modules/knowledge/ontology/model/schemas/schema.json",
        "modules/knowledge/federation/operations/__init__.py",
    )
    for path in (cur, *cur.parents):
        if any((path / marker).is_file() for marker in markers):
            return path
        if (path / "scripts").is_dir() and (
            (path / "modules").is_dir() or (path / "skills").is_dir()
        ):
            return path
    raise RuntimeError(f"cannot locate agent root from {cur}")

AGENT_ROOT = _discover_agent_root()
SCHEMA_PATH = AGENT_ROOT / 'modules/knowledge/ontology/model/schemas/schema.json'


@lru_cache(maxsize=1)
def _schema() -> dict:
    path = SCHEMA_PATH
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f'无法读取 ontology schema {path}: {exc}') from exc
    if not isinstance(data, dict):
        raise RuntimeError('ontology schema 根必须为对象')
    return data
