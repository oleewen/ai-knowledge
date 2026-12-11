#!/usr/bin/env python3
"""写入 {DOC_DIR}/INDEX-GUIDE.md 实体导航块（### 3.2 段或标记块）。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR.parents[1] / "docs-indexing" / "scripts"))
sys.path.insert(0, str(SCRIPT_DIR.parents[2] / "scripts" / "tools"))
sys.path.insert(0, str(SCRIPT_DIR.parents[1] / "docs-okf" / "scripts"))
from indexing_log import body_regions  # noqa: E402
from knowledge_validation.ontology_profile import parse_ontology_profile  # noqa: E402
import okf_lib  # noqa: E402

ENTITY_BEGIN = "<!-- docs-build:entity-index:begin -->"
ENTITY_END = "<!-- docs-build:entity-index:end -->"
ENTITY_BEGIN_LEGACY = "<!-- docs-build:entity-index -->"
ENTITY_END_LEGACY = "<!-- /docs-build:entity-index -->"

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
        return bool(ontology.get("full_id") and ontology.get("hierarchy"))
    return bool(meta.get("id") and meta.get("hierarchy"))


def load_entity_navigation_rows(bundle_root: Path) -> list[dict[str, str]]:
    """读取本层实体，返回按 ``full_id`` 排序的导航行。"""
    rows: list[dict[str, str]] = []
    for path in okf_lib.iter_bundle_markdown_files(bundle_root / "knowledge"):
        if path.is_symlink():
            continue
        meta, _body = okf_lib.parse_frontmatter(path.read_text(encoding="utf-8"))
        if not _is_entity(path, bundle_root, meta):
            continue
        ontology = meta.get("ontology")
        profile_input = {"ontology": ontology} if isinstance(ontology, Mapping) else meta
        profile = parse_ontology_profile(profile_input, allow_legacy=True)
        rows.append({
            "full_id": profile.full_id,
            "title": profile.title,
            "path": path.relative_to(bundle_root).as_posix(),
        })
    return rows


def _markdown_cell(value: str) -> str:
    return value.replace(chr(92), chr(92) * 2).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _render_entity_table(entities: Sequence[Mapping[str, str]]) -> str:
    rows = sorted(
        (
            str(entity["full_id"]),
            str(entity["title"]),
            Path(str(entity["path"])).as_posix(),
        )
        for entity in entities
    )
    full_ids = [full_id for full_id, _title, _path in rows]
    if len(full_ids) != len(set(full_ids)):
        raise ValueError("实体导航存在重复 full_id")
    lines = ["| full_id | 名称 |", "| --- | --- |"]
    for full_id, title, path in rows:
        lines.append(f"| [{_markdown_cell(full_id)}]({path}) | {_markdown_cell(title)} |")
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


def markdown_body(existing: str) -> str:
    """Mask metadata/code while retaining character offsets and line endings."""
    raw = existing.encode("utf-8")
    regions, safe_end = body_regions(raw)
    if not safe_end:
        raise ValueError("INDEX-GUIDE.md 存在未闭合的 frontmatter 或代码围栏，拒绝改写")
    pieces = []
    offset = 0
    for start, end in regions:
        pieces.append(re.sub(r"[^\r\n]", " ", raw[offset:start].decode("utf-8")))
        pieces.append(raw[start:end].decode("utf-8"))
        offset = end
    pieces.append(re.sub(r"[^\r\n]", " ", raw[offset:].decode("utf-8")))
    return "".join(pieces)


def _chapter_number(title: str) -> Optional[int]:
    """Return chapter 3/4 for Chinese or Arabic knowledge-guide headings."""
    if re.match(r"^(?:三、|3[. 、])", title):
        return 3
    if re.match(r"^(?:四、|4[. 、])", title):
        return 4
    return None


def _chapter_bounds(existing: str) -> tuple[str, dict[int, list[tuple[int, int]]]]:
    """Return masked body and unique-ish chapter bounds for chapters three/four."""
    body = markdown_body(existing)
    headings = list(re.finditer(r"^##[ \t]+([^\r\n]*)", body, re.MULTILINE))
    chapters: dict[int, list[tuple[int, int]]] = {}
    for index, heading in enumerate(headings):
        number = _chapter_number(heading.group(1).strip())
        if number not in (3, 4):
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        chapters.setdefault(number, []).append((heading.start(), heading.end(), end))
    return body, chapters


def chapter_four_bounds(existing: str) -> tuple[int, int]:
    """定位旧指南第四章实体导航段；新指南请用 ### 3.2 或标记块。"""
    _, chapters = _chapter_bounds(existing)
    entries = chapters.get(4, [])
    if len(entries) != 1:
        raise ValueError("INDEX-GUIDE.md 须有唯一实体导航标题")
    _, heading_end, chapter_end = entries[0]
    return heading_end, chapter_end


def _navigation_sections(
    existing: str,
    ignore_span: Optional[tuple[int, int]] = None,
) -> tuple[str, list[tuple[int, int, int]]]:
    """Find entity navigation sections: ### 3.2 (canonical) or legacy ### 4.5.

    A generated block may contain H3 links such as ``### 视角入口``. Those
    headings are part of the block and must not truncate its section bounds.
    """
    body, chapters = _chapter_bounds(existing)
    sections: list[tuple[int, int, int]] = []
    headings = re.finditer(r"^###[ \t]+(3\.2|4\.5)(?:[ \t]+[^\r\n]*)?\r?\n", body, re.MULTILINE)
    for heading in headings:
        number = 3 if heading.group(1).startswith("3") else 4
        for chapter_start, _, chapter_end in chapters.get(number, []):
            if chapter_start < heading.start() < chapter_end:
                section_end = chapter_end
                following = re.finditer(r"^#{1,3}[ \t]+", body[heading.end():chapter_end], re.MULTILINE)
                for candidate in following:
                    candidate_start = heading.end() + candidate.start()
                    if ignore_span and ignore_span[0] <= candidate_start < ignore_span[1]:
                        continue
                    section_end = candidate_start
                    break
                sections.append((heading.start(), heading.end(), section_end))
                break
    return body, sections


def entity_block_span(existing: str) -> Optional[tuple[int, int]]:
    """返回唯一完整标记块；拒绝残缺、重复、倒置或混用标记。"""
    body = markdown_body(existing)
    pairs = ((ENTITY_BEGIN, ENTITY_END), (ENTITY_BEGIN_LEGACY, ENTITY_END_LEGACY))
    present = [(begin, end) for begin, end in pairs if begin in body or end in body]
    if not present:
        return None
    if len(present) != 1:
        raise ValueError("实体导航混用新旧标记")
    begin, end = present[0]
    if body.count(begin) != 1 or body.count(end) != 1:
        raise ValueError("实体导航标记残缺或重复")
    start, finish = body.index(begin), body.index(end)
    if finish < start:
        raise ValueError("实体导航结束标记位于开始标记之前")
    marker_span = (start, finish + len(end))
    _, sections = _navigation_sections(existing, ignore_span=marker_span)
    containing = [
        (section_start, section_end)
        for section_start, _, section_end in sections
        if section_start <= marker_span[0] and marker_span[1] <= section_end
    ]
    if len(containing) != 1:
        raise ValueError("实体导航标记须完整位于 ### 3.2 或 ### 4.5 导航段内，禁止跨段替换")
    return marker_span


def patch_index_guide(existing: str, block: str) -> str:
    """只替换实体导航标记块；无标记时替换 3.2 或 4.5 段正文。"""
    newline = "\r\n" if "\r\n" in existing else "\n"
    block = block.replace("\r\n", "\n").rstrip().replace("\n", newline) + newline
    span = entity_block_span(existing)
    if span:
        start, end = span
        return existing[:start] + block.rstrip() + existing[end:]
    _, sections = _navigation_sections(existing)
    if len(sections) != 1:
        raise ValueError("INDEX-GUIDE.md 须有唯一「### 3.2」或「### 4.5」导航段，或实体块标记")
    _, heading_end, section_end = sections[0]
    return existing[:heading_end] + newline + block + newline + existing[section_end:]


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
        patched = patch_index_guide(existing, block)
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
