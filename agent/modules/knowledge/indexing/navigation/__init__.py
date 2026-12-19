"""Entity navigation rendering for INDEX-GUIDE.md.

Pure rendering from archived entities (using Model Profile parsing and the
indexing Blocks API). Templates owned by Navigation; Blocks performs the
managed-region replacement so build-time navigation updates never touch
bytes outside the declared block.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Optional

from modules.knowledge.indexing import blocks
from modules.knowledge.instance.document import markdown
from modules.knowledge.ontology.model.profile import parse_ontology_profile

_ASSETS = Path(__file__).resolve().parent / "assets"
_TEMPLATE = _ASSETS / "knowledge-index-template.md"

update_block = blocks.update_block
entity_block_span = blocks.entity_block_span
markdown_body = blocks.markdown_body
chapter_four_bounds = blocks.chapter_four_bounds
ENTITY_BEGIN = blocks.ENTITY_BEGIN
ENTITY_END = blocks.ENTITY_END
ENTITY_BEGIN_LEGACY = blocks.ENTITY_BEGIN_LEGACY
ENTITY_END_LEGACY = blocks.ENTITY_END_LEGACY

SCOPE_NOTE = {
    "company": "> 本层登记 **VC / BD / BSD-L1 / CAP / BL / TPL**。",
    "solution": "> 本层登记 **SLN / PL / PD / BP / BSP / BSD-L2 / BS / MDG / TS**。",
    "system": (
        "> 本层登记 **SYS / BSD-L3 / BC / AGG / AB / PM / FT / FR / UC / BR / APP / MS / DS / ENT**。"
    ),
    "application": "> 本层仅登记 **API / TBL / MW / CMP**。",
}


def scope_note(bundle: str) -> str:
    if bundle not in SCOPE_NOTE:
        raise ValueError("非标准 bundle 名须通过 --layer-scope 指定知识层")
    return SCOPE_NOTE[bundle]


def _is_entity(path: Path, bundle_root: Path, meta: Mapping[str, object]) -> bool:
    relative = path.relative_to(bundle_root)
    if relative.parts[:1] != ("knowledge",):
        return False
    if path.name in {"README.md", "INDEX-GUIDE.md", "DESIGN.md", "AGENTS.md"}:
        return False
    if any(part in {"chapters", "overview"} for part in relative.parts[1:-1]):
        return False
    ontology = meta.get("ontology")
    if isinstance(ontology, Mapping):
        return bool(ontology.get("id") and ontology.get("hierarchy"))
    return bool(meta.get("id") and meta.get("hierarchy"))


def _source_record(path: Path, bundle_root: Path, meta: Mapping[str, object]) -> dict[str, object]:
    """Overview material is an unverified candidate; other knowledge facts are archived."""
    relative = path.relative_to(bundle_root)
    ontology = meta.get("ontology")
    if isinstance(ontology, Mapping) and ontology.get("id"):
        entity: object = {"id": ontology.get("id")}
    elif meta.get("id"):
        entity = {"id": meta.get("id")}
    else:
        entity = None
    status = "candidate" if "overview" in relative.parts else "archived"
    return {"status": status, "entity": entity}


def _classify_archived(record: Mapping) -> bool:
    """Local archive classification: only ``archived`` rows enter navigation."""
    status = record.get("status")
    if status == "archived":
        return True
    if status != "candidate":
        raise ValueError(f"无法分类的来源状态: {status!r}")
    return False


def load_entity_navigation_rows(bundle_root: Path) -> list[dict[str, str]]:
    """Read archived entities for one layer and return rows sorted by ``id``."""
    bundle_root = Path(bundle_root).resolve()
    rows: list[dict[str, str]] = []
    for path in markdown.iter_bundle_markdown_files(bundle_root / "knowledge"):
        path = path.resolve()
        if path.is_symlink():
            continue
        meta, _body = markdown.parse_frontmatter(path.read_text(encoding="utf-8"))
        record = _source_record(path, bundle_root, meta)
        if not _classify_archived(record):
            continue
        if not _is_entity(path, bundle_root, meta):
            continue
        ontology = meta.get("ontology")
        profile_input = {"ontology": ontology} if isinstance(ontology, Mapping) else meta
        profile = parse_ontology_profile(profile_input, allow_legacy=True)
        rows.append({
            "id": profile.id,
            "title": profile.title,
            "path": path.relative_to(bundle_root).as_posix(),
        })
    return rows


def _markdown_cell(value: str) -> str:
    return value.replace(chr(92), chr(92) * 2).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _render_entity_table(entities: Sequence[Mapping[str, str]]) -> str:
    rows = sorted(
        (
            str(entity["id"]),
            str(entity["title"]),
            Path(str(entity["path"])).as_posix(),
        )
        for entity in entities
    )
    full_ids = [id for id, _title, _path in rows]
    if len(full_ids) != len(set(full_ids)):
        raise ValueError("实体导航存在重复 id")
    lines = ["| id | 名称 |", "| --- | --- |"]
    for id, title, path in rows:
        lines.append(f"| [{_markdown_cell(id)}]({path}) | {_markdown_cell(title)} |")
    return "\n".join(lines)


def render_knowledge_index(
    bundle_root: Path,
    bundle: str = "application",
    *,
    entities: Optional[Sequence[Mapping[str, str]]] = None,
) -> str:
    """Render this layer's entity navigation inner block."""
    rows = list(entities) if entities is not None else load_entity_navigation_rows(bundle_root)
    template = _TEMPLATE.read_text(encoding="utf-8")
    inner = template.split(ENTITY_BEGIN, 1)[1].split(ENTITY_END, 1)[0].strip()
    inner = inner.replace("> {层范围短注}", scope_note(bundle))
    inner = inner.replace("{实体导航表}", _render_entity_table(rows))
    return inner + "\n"


def render_entity_index_block(
    bundle_root: Path,
    bundle: str = "application",
    *,
    entities: Optional[Sequence[Mapping[str, str]]] = None,
) -> str:
    inner = render_knowledge_index(bundle_root, bundle, entities=entities).rstrip()
    return f"{ENTITY_BEGIN}\n{inner}\n{ENTITY_END}\n"


def patch_index_guide(existing: str, block: str) -> str:
    """Replace only the entity navigation block (or ### 3.2 / legacy ### 4.5 section)."""
    return update_block(existing, block)


def _repo_root() -> Path:
    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".docsconfig").is_file() or (candidate / ".git").exists():
            return candidate
    raise ValueError("当前目录上方未找到 .docsconfig/.git；请进入目标仓或传 --repo")


def _bundle_root(repo: Path, bundle: str) -> Path:
    relative = Path(bundle)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("--bundle 须为仓库内相对目录")
    root = (repo / relative).resolve()
    if repo not in root.parents or not root.is_dir():
        raise ValueError(f"bundle 不存在或越出仓库: {root}")
    return root


def main(argv: Optional[list[str]] = None, *, repo_resolver=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, help="仓库内文档目录，如 application 或 docs")
    parser.add_argument("--repo", type=Path, help="目标仓库根；默认从当前目录上溯")
    parser.add_argument("--layer-scope", choices=tuple(SCOPE_NOTE), help="知识层；标准 bundle 名可省略")
    parser.add_argument("--dry-run", action="store_true", help="校验目标并输出导航块，不写文件")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        repo = args.repo.resolve() if args.repo else (repo_resolver or _repo_root)()
        bundle_root = _bundle_root(repo, args.bundle)
        layer = args.layer_scope or args.bundle
        block = render_entity_index_block(bundle_root, layer)
        out_path = bundle_root / "INDEX-GUIDE.md"
        if out_path.is_symlink():
            raise ValueError("INDEX-GUIDE.md 不得为符号链接")
        with out_path.open(encoding="utf-8", newline="") as stream:
            existing = stream.read()
        patched = update_block(existing, block)
        if args.dry_run:
            print(block, end="")
        elif patched != existing:
            with out_path.open("w", encoding="utf-8", newline="") as stream:
                stream.write(patched)
            print(f"patched {out_path.relative_to(repo)} 实体导航块")
        else:
            print(f"unchanged {out_path.relative_to(repo)}")
        return 0
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


__all__ = [
    "ENTITY_BEGIN",
    "_repo_root",
    "ENTITY_BEGIN_LEGACY",
    "ENTITY_END",
    "ENTITY_END_LEGACY",
    "SCOPE_NOTE",
    "chapter_four_bounds",
    "entity_block_span",
    "load_entity_navigation_rows",
    "main",
    "markdown_body",
    "patch_index_guide",
    "render_entity_index_block",
    "render_knowledge_index",
    "scope_note",
    "update_block",
]
