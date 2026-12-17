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

from . import frontmatter

def _discover_agent_root(start: Path | None = None) -> Path:
    cur = (start or Path(__file__)).resolve().parent
    markers = (
        "dev/migrations/ontology-v1/fixtures/schema.json",
        "modules/knowledge/ontology/model/schemas/schema.json",
        "modules/knowledge/federation/src/operations.py",
    )
    for path in (cur, *cur.parents):
        if any((path / marker).is_file() for marker in markers):
            return path
        if (path / "scripts").is_dir() and (
            (path / "modules").is_dir() or (path / "dev").is_dir() or (path / "skills").is_dir()
        ):
            return path
    raise RuntimeError(f"cannot locate agent root from {cur}")

AGENT_ROOT = _discover_agent_root()
SCHEMA_PATH = AGENT_ROOT / "modules/knowledge/ontology/model/schemas/schema.json"
SCHEMA_FALLBACK = AGENT_ROOT / "dev/migrations/ontology-v1/fixtures/schema.json"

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
VALID_LAYER_SCOPES = frozenset({"application", "system", "solution", "company"})
ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")
ISO8601_TZ_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$"
)
SESSION_DRAFT_DIRS = frozenset({"specs", "plans"})


@lru_cache(maxsize=1)
def _schema() -> dict:
    path = SCHEMA_PATH if SCHEMA_PATH.is_file() else SCHEMA_FALLBACK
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
        if item.get("abstract") and hierarchy == "BSD":
            hierarchy_to_type[hierarchy] = str(item["type"])
            hierarchy_to_perspective[hierarchy] = str(item["perspective"])
            for level in item.get("levels", []):
                concrete = f"BSD-L{level['level']}"
                hierarchy_to_type[concrete] = str(item["type"])
                hierarchy_to_perspective[concrete] = str(item["perspective"])
                hierarchy_to_layer[concrete] = str(level["layer"])
            continue
        if item.get("abstract"):
            continue
        hierarchy_to_type[hierarchy] = str(item["type"])
        hierarchy_to_perspective[hierarchy] = str(item["perspective"])
        if item.get("layer"):
            hierarchy_to_layer[hierarchy] = str(item["layer"])
    return hierarchy_to_type, hierarchy_to_perspective, hierarchy_to_layer


HIERARCHY_TO_TYPE = _type_maps()[0]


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
    if hierarchy == "BSD":
        if id and id.endswith("-L3"):
            return "system"
        if id and id.endswith("-L2"):
            return "solution"
        if layer_scope:
            return layer_scope
        if id:
            return "company"
        return "system"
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


_SYSTEM_HOST_PARENT_PARTS = {"BC": 2, "AGG": 3, "FT": 2, "FR": 3}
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
    ("company", "BSD"): 1,
    ("company", "CAP"): 1,
    ("system", "PM"): 1,
    ("system", "ENT"): 2,
    ("system", "APP"): 1,
    ("system", "MS"): 2,
    ("system", "BSD"): 1,
    ("system", "DS"): 1,
    ("solution", "BSD"): 1,
    ("solution", "PD"): 1,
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
    layer = hierarchy_first_layer(prefix, id)
    if prefix == "BSD" and layer == "company":
        layer = bundle
    if layer != bundle:
        raise ValueError(f"entity_relpath: {bundle} does not land {prefix} files")

    if bundle == "company":
        if perspective == "business" and prefix == "VC":
            return f"knowledge/business/{id}/{id}.md"
        if perspective == "business" and prefix == "BD":
            return f"knowledge/business/BD/{id}/{id}.md"
        if perspective == "business" and prefix == "BL":
            return f"knowledge/business/BL/{id}.md"
        if perspective == "business" and prefix == "BSD":
            bd = _require_single_parent(prefix, path_parent, "BD id")
            return f"knowledge/business/BD/{bd}/{id}.md"
        if perspective == "business" and prefix == "CAP":
            vc = _require_single_parent(prefix, path_parent, "VC id")
            return f"knowledge/business/{vc}/CAP/{id}.md"
        if perspective == "technical" and prefix == "TPL":
            return f"knowledge/technical/TPL/{id}.md"
        raise ValueError(f"entity_relpath: company does not land {prefix} files")

    if bundle == "system":
        if perspective == "business" and prefix == "BSD":
            host = _require_single_parent(prefix, path_parent, "BSD-L2 host id")
            return f"knowledge/business/{host}/{id}/{id}.md"
        if perspective == "product" and prefix == "PM":
            pd = _require_single_parent(prefix, path_parent, "PD id")
            return f"knowledge/product/{pd}/{id}/{id}.md"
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
        if perspective in {"business", "product"} and prefix in (
            _SYSTEM_HOST_PARENT_PARTS.keys() | _SYSTEM_LEAF_PARENT_PARTS.keys()
        ):
            return _system_nested_relpath(perspective, id, prefix, path_parent)
        if perspective == "data" and prefix == "DS":
            host = _require_single_parent(prefix, path_parent, "MDG host id")
            return f"knowledge/data/{host}/{id}/{id}.md"
        if perspective == "data" and prefix == "ENT":
            parts = [part for part in (path_parent or "").split("/") if part]
            if len(parts) != 2:
                raise ValueError("entity_relpath: system ENT requires path_parent (MDG/DS)")
            return f"knowledge/data/{'/'.join(parts)}/{id}.md"
        raise ValueError(f"entity_relpath: system does not land {prefix} files")

    if bundle == "solution":
        if perspective == "business" and prefix == "BSD":
            l1 = _require_single_parent(prefix, path_parent, "BSD-L1 host id")
            if not re.fullmatch(r"BSD-[A-Za-z0-9_-]+", l1) or hierarchy_first_layer("BSD", l1) != "company":
                raise ValueError("entity_relpath: solution BSD requires a BSD-L1 host id")
            return f"knowledge/business/{l1}/{id}/{id}.md"
        if perspective == "product" and prefix == "PL":
            return f"knowledge/product/{id}/{id}.md"
        if perspective == "product" and prefix == "PD":
            pl = _require_single_parent(prefix, path_parent, "PL id")
            return f"knowledge/product/{pl}/{id}.md"
        if perspective == "product" and prefix in ("BP", "BSP"):
            return f"knowledge/product/BP/{id}.md"
        if perspective == "business" and prefix == "BS":
            return f"knowledge/business/BS/{id}.md"
        if perspective == "application" and prefix == "SLN":
            return f"knowledge/application/{id}.md"
        if perspective == "data" and prefix == "MDG":
            return f"knowledge/data/{id}.md"
        if perspective == "technical" and prefix == "TS":
            return f"knowledge/technical/TS/{id}.md"
        raise ValueError(f"entity_relpath: solution does not land {prefix} files")

    if perspective == "application" and prefix == "API":
        parts = (path_parent or "").split("/")
        if len(parts) != 2 or not re.fullmatch(r"APP-[A-Za-z0-9_-]+", parts[0]) or not re.fullmatch(r"MS-[A-Za-z0-9_-]+", parts[1]):
            raise ValueError("entity_relpath: application API requires verified APP/MS path_parent")
        return f"knowledge/application/{path_parent}/{id}/{id}.md"
    if perspective == "data" and prefix == "TBL":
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
