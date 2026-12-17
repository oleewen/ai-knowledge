#!/usr/bin/env python3
"""写入 {DOC_DIR}/INDEX-GUIDE.md 实体导航块（### 3.2 段或标记块）。"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Optional

SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = SCRIPT_DIR.parents[2]
_TOOLS = _AGENT_ROOT / "dev" / "tooling" / "tools"
if not _TOOLS.is_dir():
    _TOOLS = _AGENT_ROOT / "scripts" / "tools"
sys.path.insert(0, str(_TOOLS))
from knowledge_validation import document  # noqa: E402
from knowledge_validation.ontology_profile import parse_ontology_profile  # noqa: E402


def _load_agent_module(relative: str, module_name: str):
    """向上查找模块文件，不按固定父目录层数拼接。"""
    start = Path(__file__).resolve().parent
    for directory in (start, *start.parents):
        candidate = directory / relative
        if not candidate.is_file():
            continue
        spec = importlib.util.spec_from_file_location(module_name, candidate)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    raise ImportError(f"未找到 {relative}")


_blocks = _load_agent_module(
    "modules/knowledge/indexing/src/blocks.py",
    "knowledge_indexing_blocks",
)
_authoring = _load_agent_module(
    "modules/knowledge/authoring/src/source.py",
    "knowledge_authoring_source",
)
update_block = _blocks.update_block
entity_block_span = _blocks.entity_block_span
markdown_body = _blocks.markdown_body
chapter_four_bounds = _blocks.chapter_four_bounds
classify_source = _authoring.classify_source
ENTITY_BEGIN = _blocks.ENTITY_BEGIN
ENTITY_END = _blocks.ENTITY_END
ENTITY_BEGIN_LEGACY = _blocks.ENTITY_BEGIN_LEGACY
ENTITY_END_LEGACY = _blocks.ENTITY_END_LEGACY

_SCOPE_NOTE = {
    "company": "> 本层登记 **VC / BD / BSD-L1 / CAP / BL / TPL**。",
    "solution": "> 本层登记 **SLN / PL / PD / BP / BSP / BSD-L2 / BS / MDG / TS**。",
    "system": (
        "> 本层登记 **SYS / BSD-L3 / BC / AGG / AB / PM / FT / FR / UC / BR / APP / MS / DS / ENT**。"
    ),
    "application": "> 本层仅登记 **API / TBL / MW / CMP**。",
}

def _repo_root() -> Path:
    """从调用目录定位消费仓，不跟随技能安装目录。"""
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


def _scope_note(bundle: str) -> str:
    if bundle not in _SCOPE_NOTE:
        raise ValueError("非标准 bundle 名须通过 --layer-scope 指定知识层")
    return _SCOPE_NOTE[bundle]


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
    """overview 中的材料是未核验候选；其余 knowledge 事实按已归档分类。"""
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


def load_entity_navigation_rows(bundle_root: Path) -> list[dict[str, str]]:
    """读取本层已归档实体，返回按 ``id`` 排序的导航行。

    候选与缺实体的阻断记录不能当作可构建来源。
    """
    rows: list[dict[str, str]] = []
    for path in document.iter_bundle_markdown_files(bundle_root / "knowledge"):
        if path.is_symlink():
            continue
        meta, _body = document.parse_frontmatter(path.read_text(encoding="utf-8"))
        record = _source_record(path, bundle_root, meta)
        if classify_source(record) != "archived":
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
    """渲染本层实体导航；调用方可传入迁移计划中的目标实体行。"""
    rows = list(entities) if entities is not None else load_entity_navigation_rows(bundle_root)
    template = (SCRIPT_DIR.parent / "assets" / "knowledge-index-template.md").read_text(encoding="utf-8")
    inner = template.split(ENTITY_BEGIN, 1)[1].split(ENTITY_END, 1)[0].strip()
    inner = inner.replace("> {层范围短注}", _scope_note(bundle))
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
    """只替换实体导航标记块；无标记时替换 3.2 或 4.5 段正文。"""
    return update_block(existing, block)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, help="仓库内文档目录，如 application 或 docs")
    parser.add_argument("--repo", type=Path, help="目标仓库根；默认从当前目录上溯")
    parser.add_argument("--layer-scope", choices=tuple(_SCOPE_NOTE), help="知识层；标准 bundle 名可省略")
    parser.add_argument("--dry-run", action="store_true", help="校验目标并输出导航块，不写文件")
    args = parser.parse_args(argv)
    try:
        repo = args.repo.resolve() if args.repo else _repo_root()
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


if __name__ == "__main__":
    raise SystemExit(main())
