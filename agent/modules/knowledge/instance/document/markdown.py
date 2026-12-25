"""Markdown metadata, traversal, and canonical entity path helpers.

This module is the non-skill home for rules shared by validation, extraction,
and ontology tooling. It reads the ontology schema for type mappings and does
not depend on any installed skill package.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator, Optional

from modules.knowledge.ontology.model import frontmatter

_ONTOLOGY_ROOT = Path(__file__).resolve().parents[2] / "ontology"
SCHEMA_PATH = _ONTOLOGY_ROOT / "model" / "schemas" / "schema.json"

RESERVED_NAMES = frozenset({
    "index.md",
    "log.md",
    "INDEX-GUIDE.md",
    "KNOWLEDGE-INDEX.md",
    "TODO-LIST.md",
})
REQUIRED_FRONTMATTER_FIELDS = (
    "type",
    "title",
    "description",
    "tags",
    "timestamp",
    "id",
    "perspective",
    "hierarchy",
    "layer_scope",
)
REQUIRED_SECTIONS = ("关系", "跨视角", "详细说明")
VALID_LAYER_SCOPES = frozenset({"application", "system", "business", "enterprise"})
ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")
ISO8601_TZ_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$"
)
SESSION_DRAFT_DIRS = frozenset({"specs", "plans"})


@lru_cache(maxsize=1)
def _schema() -> dict:
    path = SCHEMA_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 ontology schema {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"ontology schema 根必须为对象: {path}")
    return data


@lru_cache(maxsize=1)
def _type_maps() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    hierarchy_to_type: dict[str, str] = {}
    hierarchy_to_perspective: dict[str, str] = {}
    hierarchy_to_layer: dict[str, str] = {}
    for item in _schema()["classes"]["types"]:
        hierarchy = str(item["hierarchy"])
        perspective = str(item["perspective"])
        if item.get("abstract") and item.get("levels"):
            hierarchy_to_type[hierarchy] = str(item["type"])
            hierarchy_to_perspective[hierarchy] = perspective
            for level in item["levels"]:
                concrete = f"{hierarchy}-L{level['level']}"
                hierarchy_to_type[concrete] = str(item["type"])
                hierarchy_to_perspective[concrete] = perspective
                hierarchy_to_layer[concrete] = str(level["layer"])
            continue
        if item.get("abstract"):
            continue
        hierarchy_to_type[hierarchy] = str(item["type"])
        hierarchy_to_perspective[hierarchy] = perspective
        if item.get("layer"):
            hierarchy_to_layer[hierarchy] = str(item["layer"])
    return hierarchy_to_type, hierarchy_to_perspective, hierarchy_to_layer

HIERARCHY_TO_TYPE = _type_maps()[0]

HIERARCHY_LEVELS = {
    str(item["hierarchy"]): {int(level["level"]): str(level["layer"]) for level in item["levels"]}
    for item in _schema()["classes"]["types"]
    if item.get("abstract") and item.get("levels")
}


def parse_iso8601(value: str) -> datetime:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(normalized)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Return parsed frontmatter and body; malformed metadata fails closed."""
    match = frontmatter.FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    metadata = frontmatter.parse(match.group(1))
    return metadata, text[match.end():]


def has_session_drafts(directory: Path) -> bool:
    return directory.name == "superpowers" and any(
        (directory / name).is_dir() and not (directory / name).is_symlink()
        for name in SESSION_DRAFT_DIRS
    )


def is_session_excluded(path: Path) -> bool:
    """Exclude fixed session draft trees in lexical and resolved forms."""
    for candidate in (Path(os.path.abspath(path)), path.resolve()):
        parts = candidate.parts
        if ".sdd" in parts or ".superpowers" in parts:
            return True
        if any(
            parent == "superpowers" and child in SESSION_DRAFT_DIRS
            for parent, child in zip(parts, parts[1:])
        ):
            return True
        if candidate.name != "superpowers" or not candidate.is_dir() or candidate.is_symlink():
            continue
        children = list(candidate.iterdir())
        if children and all(
            child.name in SESSION_DRAFT_DIRS and child.is_dir() and not child.is_symlink()
            for child in children
        ):
            return True
    return False


def iter_bundle_markdown_files(bundle_root: Path) -> Iterator[Path]:
    """Yield Markdown files while skipping sessions, hidden directories, and directory links."""
    root = Path(bundle_root).resolve()
    if not root.is_dir() or is_session_excluded(bundle_root):
        return
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".")
            and not (Path(current) / name).is_symlink()
            and not is_session_excluded(Path(current) / name)
        )
        for filename in sorted(filenames):
            path = Path(current) / filename
            if filename.endswith(".md") and not is_session_excluded(path):
                yield path


def hierarchy_to_type(hierarchy: str) -> str:
    return HIERARCHY_TO_TYPE.get(hierarchy, hierarchy)


def hierarchy_to_perspective(hierarchy: str) -> Optional[str]:
    return _type_maps()[1].get(hierarchy)


def hierarchy_first_layer(
    hierarchy: str,
    id: Optional[str] = None,
    layer_scope: Optional[str] = None,
) -> Optional[str]:
    levels = HIERARCHY_LEVELS.get(hierarchy)
    if levels is not None:
        if id and re.search(r"-L(\d+)$", id):
            level = int(re.search(r"-L(\d+)$", id).group(1))
            if level in levels:
                return levels[level]
        if layer_scope:
            return layer_scope
        return levels[min(levels)]
    return _type_maps()[2].get(hierarchy)

def _id_prefix(id: str) -> str:
    return id.rsplit("/", 1)[-1].split("-", 1)[0]


def _require_single_parent(prefix: str, path_parent: Optional[str], role: str) -> str:
    parent = (path_parent or "").strip()
    if not parent or "/" in parent:
        raise ValueError(f"entity_relpath: {prefix} requires path_parent ({role})")
    return parent


_REL_ID_RE = re.compile(r"[A-Z][A-Z0-9]*-[A-Za-z0-9_-]+")


def relation_path_parent(body: str, local_ids: Optional[set] = None) -> Optional[str]:
    """Read a same-bundle parent from ``parent`` then ``implements_to``."""
    match = re.search(r"^## 关系\s*$", body, re.M)
    if not match:
        return None
    rest = body[match.end():]
    nxt = re.search(r"^## ", rest, re.M)
    section = rest[:nxt.start()] if nxt else rest

    def pick(verb: str) -> Optional[str]:
        for line in section.splitlines():
            found = re.match(rf"^-\s*{verb}\s*:\s*(.*)$", line.strip())
            if not found:
                continue
            for item in _REL_ID_RE.findall(found.group(1)):
                if local_ids is not None and item not in local_ids:
                    continue
                return item
        return None

    return pick("parent") or pick("implements_to")


_SYSTEM_HOST_PARENT_PARTS = {"BC": 2, "AGG": 3, "DE": 3, "VO": 1, "DMS": 3, "EVT": 1, "FT": 2, "FR": 3, "SR": 1}
_SYSTEM_LEAF_PARENT_PARTS = {"AB": 4, "UC": 4, "BR": 4}


def _system_nested_relpath(
    perspective: str,
    id: str,
    prefix: str,
    path_parent: Optional[str],
) -> str:
    host = prefix in _SYSTEM_HOST_PARENT_PARTS
    need = (
        _SYSTEM_HOST_PARENT_PARTS[prefix]
        if host
        else _SYSTEM_LEAF_PARENT_PARTS[prefix]
    )
    parts = [part for part in (path_parent or "").split("/") if part]
    if len(parts) != need:
        raise ValueError(
            f"entity_relpath: system {prefix} requires a parent directory chain of {need}"
        )
    chain = "/".join(parts)
    if host:
        return f"knowledge/{perspective}/{chain}/{id}/{id}.md"
    return f"knowledge/{perspective}/{chain}/{id}.md"


def system_nested_parent_count(prefix: str) -> Optional[int]:
    if prefix in _SYSTEM_HOST_PARENT_PARTS:
        return _SYSTEM_HOST_PARENT_PARTS[prefix]
    if prefix in _SYSTEM_LEAF_PARENT_PARTS:
        return _SYSTEM_LEAF_PARENT_PARTS[prefix]
    return None


_SINGLE_PARENT_COUNT = {
    ("enterprise", "BSD"): 1,
    ("enterprise", "TC"): 0,
    ("business", "BSD"): 1,
    ("business", "BO"): 0,
    ("business", "BP"): 1,
    ("business", "TC"): 0,
    ("system", "PM"): 1,
    ("system", "ENT"): 2,
    ("system", "APP"): 1,
    ("system", "MS"): 2,
    ("system", "BSD"): 1,
    ("system", "DS"): 1,
    ("business", "PD"): 1,
    ("business", "BS"): 0,
    ("business", "SCN"): 0,
    ("business", "ROLE"): 1,
    ("business", "DD"): 0,
    ("application", "AC"): 2,
    ("application", "API"): 2,
    ("application", "TBL"): 1,
    ("application", "CMP"): 1,
}


def relpath_parent_count(prefix: str, bundle: str) -> Optional[int]:
    if bundle == "system":
        nested = system_nested_parent_count(prefix)
        if nested:
            return nested
    return _SINGLE_PARENT_COUNT.get((bundle, prefix))


def entity_relpath(
    perspective: str,
    id: str,
    path_parent: Optional[str] = None,
    bundle: str = "application",
) -> str:
    """Return the canonical bundle-relative path, never inventing host context."""
    prefix = _id_prefix(id)
    levels = HIERARCHY_LEVELS.get(prefix)
    if levels is not None:
        level = 1
        match = re.search(r"-L(\d+)$", id)
        if match and int(match.group(1)) in levels:
            level = int(match.group(1))
        layer = levels[level]
    else:
        layer = hierarchy_first_layer(prefix, id)
    if prefix == "BSD" and layer == "enterprise":
        layer = bundle
    if layer != bundle:
        raise ValueError(f"entity_relpath: {bundle} does not land {prefix} files")

    if bundle == "enterprise":
        if perspective == "business" and prefix == "VC":
            return f"knowledge/business/{id}/{id}.md"
        if perspective == "business" and prefix == "BD":
            return f"knowledge/business/BD/{id}/{id}.md"
        if perspective == "business" and prefix == "BSD":
            bd = _require_single_parent(prefix, path_parent, "BD id")
            return f"knowledge/business/BD/{bd}/{id}.md"
        if perspective == "business" and prefix == "EC":
            host = _require_single_parent(prefix, path_parent, "BD/VC id")
            return f"knowledge/business/{host}/{prefix}/{id}.md"
        if perspective == "business" and prefix == "BS":
            return f"knowledge/business/BS/{id}.md"
        if perspective == "business" and prefix == "BU":
            return f"knowledge/business/BU/{id}.md"
        if perspective == "business" and prefix == "VS":
            return f"knowledge/business/VS/{id}/{id}.md"
        if perspective == "business" and prefix == "BI":
            return f"knowledge/business/BI/{id}/{id}.md"
        if perspective == "technical" and prefix == "TC":
            return f"knowledge/technical/TC/{id}.md"
        # TPL is a topic/view in the target v2 contract; legacy enterprise
        # references may still be read directly, but no new TPL entity is
        # authored in the enterprise layer.
        raise ValueError(f"entity_relpath: enterprise does not land {prefix} files")

    if bundle == "business":
        if perspective == "business" and prefix == "BSD":
            l1 = _require_single_parent(prefix, path_parent, "BSD-L1 host id")
            if not re.fullmatch(r"BSD-[A-Za-z0-9_-]+", l1) or hierarchy_first_layer("BSD", l1) != "enterprise":
                raise ValueError("entity_relpath: business BSD requires a BSD-L1 host id")
            return f"knowledge/business/{l1}/{id}/{id}.md"
        if perspective == "business" and prefix in ("RR", "ROLE"):
            return f"knowledge/business/{prefix}/{id}.md"
        if perspective == "business" and prefix == "BP":
            # v2 BPs are solution-level reusable process definitions, not BU-owned.
            return f"knowledge/business/BP/{id}/{id}.md"
        if perspective == "business" and prefix in ("DC", "ACT", "SCN", "BE"):
            return f"knowledge/business/{prefix}/{id}/{id}.md"
        if perspective == "business" and prefix == "BO":
            return f"knowledge/business/BO/{id}/{id}.md"
        if perspective == "business" and prefix == "BU":
            return f"knowledge/business/BU/{id}.md"
        if perspective == "product" and prefix == "PD":
            return f"knowledge/product/PD/{id}/{id}.md"
        if perspective == "data" and prefix == "DD":
            return f"knowledge/data/DD/{id}/{id}.md"
        if perspective == "business" and prefix == "BR":
            return f"knowledge/business/BR/{id}/{id}.md"
        raise ValueError(f"entity_relpath: business does not land {prefix} files")

    if bundle == "system":
        if perspective == "business" and prefix == "BSD":
            host = _require_single_parent(prefix, path_parent, "BSD-L2 host id")
            return f"knowledge/business/{host}/{id}/{id}.md"
        if perspective == "business" and prefix in ("BC", "AGG", "AB", "DE", "DMS", "EVT", "VO"):
            return _system_nested_relpath(perspective, id, prefix, path_parent)
        if perspective == "product" and prefix == "PM":
            pd = _require_single_parent(prefix, path_parent, "PD id")
            return f"knowledge/product/{pd}/{id}/{id}.md"
        if perspective == "product" and prefix in ("FT", "FR", "UC", "BR", "SR"):
            return f"knowledge/product/{prefix}/{id}/{id}.md"
        if perspective == "application" and prefix == "SYS":
            return f"knowledge/application/{id}/{id}.md"
        if perspective == "application" and prefix == "APP":
            parent = _require_single_parent(prefix, path_parent, "SYS id")
            return f"knowledge/application/{parent}/{id}/{id}.md"
        if perspective == "application" and prefix == "MS":
            parts = [part for part in (path_parent or "").split("/") if part]
            if len(parts) != 2:
                raise ValueError("entity_relpath: system MS requires path_parent (SYS/APP)")
            return f"knowledge/application/{'/'.join(parts)}/{id}/{id}.md"
        if perspective == "application" and prefix == "SC":
            return f"knowledge/application/{prefix}/{id}/{id}.md"
        if perspective == "data" and prefix == "DD":
            return f"knowledge/data/DD/{id}/{id}.md"
        if perspective == "data" and prefix == "DS":
            host = _require_single_parent(prefix, path_parent, "DD host id")
            return f"knowledge/data/{host}/{id}/{id}.md"
        if perspective == "data" and prefix == "ENT":
            parts = [part for part in (path_parent or "").split("/") if part]
            if len(parts) != 2:
                raise ValueError("entity_relpath: system ENT requires path_parent (DD/DS)")
            return f"knowledge/data/{'/'.join(parts)}/{id}.md"
        if perspective == "technical" and prefix == "TC":
            return f"knowledge/technical/TC/{id}.md"

    if perspective == "application" and prefix == "AC":
        parts = [part for part in (path_parent or "").split("/") if part]
        if len(parts) != 2 or not re.fullmatch(r"APP-[A-Za-z0-9_-]+", parts[0]) or not re.fullmatch(r"MS-[A-Za-z0-9_-]+", parts[1]):
            raise ValueError("entity_relpath: application AC requires verified APP/MS path_parent")
        return f"knowledge/application/{path_parent}/{id}.md"
    if perspective == "application" and prefix == "API":
        parts = (path_parent or "").split("/")
        if len(parts) != 2 or not re.fullmatch(r"APP-[A-Za-z0-9_-]+", parts[0]) or not re.fullmatch(r"MS-[A-Za-z0-9_-]+", parts[1]):
            raise ValueError("entity_relpath: application API requires verified APP/MS path_parent")
        return f"knowledge/application/{path_parent}/{id}/{id}.md"
    if perspective == "data" and prefix in ("TBL", "PDS"):
        parent = _require_single_parent(prefix, path_parent, "ENT id")
        return f"knowledge/data/{parent}/{id}.md"
    if perspective == "technical" and prefix == "MW":
        return f"knowledge/technical/{id}/{id}.md"
    if perspective == "technical" and prefix == "CMP":
        parent = _require_single_parent(prefix, path_parent, "MW id")
        return f"knowledge/technical/{parent}/{id}.md"
    raise ValueError(f"entity_relpath: application does not land {prefix} files")

def is_concept_file(path: Path) -> bool:
    return path.suffix == ".md" and path.name not in RESERVED_NAMES
