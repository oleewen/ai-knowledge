#!/usr/bin/env python3
"""为 OKF bundle 目录生成 index.md（bundle 根仅更新 OKF 区块）。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import AbstractSet, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import okf_lib  # noqa: E402
from artifact_checks import check_output, okf_block_span  # noqa: E402


def _repo_root() -> Path:
    return okf_lib.find_repo_root(Path(__file__).resolve())


def _bundle_root(repo: Path, bundle: str) -> Path:
    return (repo / bundle).resolve()


def _is_bundle_root(bundle_root: Path, directory: Path) -> bool:
    return directory.resolve() == bundle_root.resolve()


def _concept_entries(directory: Path, identities=None) -> List[Tuple[str, str, str]]:
    entries: List[Tuple[str, str, str]] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or not okf_lib.is_concept_file(path):
            continue
        meta, _ = okf_lib.parse_frontmatter(path.read_text(encoding="utf-8"))
        if not meta.get("id"):
            continue
        title = str(meta.get("title") or path.stem)
        if str(meta.get('id','')).split('-')[0] in ('APP','MS','API') and identities is not None:
            title += ' · '+identities.get(path.resolve(), str(meta['id'])+'（身份待核实）')
        desc = meta.get("description")
        desc_text = "" if desc is None else str(desc)
        entries.append((title, path.name, desc_text))
    return entries


def _subdir_description(subdir: Path) -> str:
    index_path = subdir / "index.md"
    if index_path.is_file():
        meta, _ = okf_lib.parse_frontmatter(index_path.read_text(encoding="utf-8"))
        desc = meta.get("description") or meta.get("title")
        if desc is not None:
            return str(desc)
    anchor = subdir / f"{subdir.name}.md"
    if anchor.is_file():
        meta, _ = okf_lib.parse_frontmatter(anchor.read_text(encoding="utf-8"))
        desc = meta.get("description") or meta.get("title")
        if desc is not None:
            return str(desc)
    return ""


def _subdir_link(
    subdir: Path, planned_directories: AbstractSet[Path] = frozenset()
) -> Optional[str]:
    """子目录入口优先 README；index 可已存在或计划在本轮生成。"""
    readme = subdir / "README.md"
    if readme.is_file():
        return f"{subdir.name}/README.md"
    index = subdir / "index.md"
    if index.is_file() or subdir in planned_directories:
        return f"{subdir.name}/index.md"
    return None


def _subdir_entries(
    directory: Path, planned_directories: AbstractSet[Path] = frozenset()
) -> List[Tuple[str, str, str]]:
    entries: List[Tuple[str, str, str]] = []
    for path in sorted(directory.iterdir()):
        if (
            path.is_symlink()
            or not path.is_dir()
            or path.name.startswith(".")
            or okf_lib.is_session_excluded(path)
        ):
            continue
        link = _subdir_link(path, planned_directories)
        if link is None:
            print(
                f"warn: 跳过无 README/index 的子目录: {path}",
                file=sys.stderr,
            )
            continue
        entries.append((path.name, link, _subdir_description(path)))
    return entries


def _bullet(title: str, link: str, desc: str) -> str:
    if desc:
        return f"* [{title}]({link}) - {desc}"
    return f"* [{title}]({link})"


SECTION_TITLE_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_RE_SENTINEL_LINE = re.compile(
    r"^\s*<!--\s*(okf:begin|okf:end|docs-indexing:begin|docs-indexing:end)\s*-->\s*$"
)


def _extract_section(text: str, title: str) -> str:
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = SECTION_TITLE_RE.match(lines[i])
        if not m:
            i += 1
            continue
        level = len(m.group(1))
        heading = m.group(2).strip()
        if heading != title:
            i += 1
            continue
        i += 1
        start = i
        while i < len(lines):
            m2 = SECTION_TITLE_RE.match(lines[i])
            if m2 and len(m2.group(1)) <= level:
                break
            i += 1
        content = "\n".join(lines[start:i]).strip()
        return content
    return ""

def _sanitize_preserved_section(content: str) -> str:
    if not content:
        return ""
    lines = [ln for ln in content.splitlines() if not _RE_SENTINEL_LINE.match(ln)]
    return "\n".join(lines).strip()


def _render_related_indexes(
    directory: Path, planned_directories: AbstractSet[Path] = frozenset()
) -> str:
    if directory.name == "knowledge":
        return "（暂无）"
    parent = directory.parent
    lines: List[str] = []
    if (parent / "index.md").exists() or parent in planned_directories:
        lines.append("- 上一级索引：[../index.md](../index.md)")
    if (parent / "README.md").exists():
        lines.append("- 上一级说明：[../README.md](../README.md)")
    if not lines:
        return "（暂无）"
    return "\n".join(lines)


def _render_directory_files(directory: Path, identities=None) -> str:
    concept_files = {link for _, link, _ in _concept_entries(directory, identities)}
    other: List[str] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        if path.name in {"index.md", "README.md"}:
            continue
        if path.name in concept_files:
            continue
        other.append(path.name)
    lines: List[str] = []
    concepts = _concept_entries(directory, identities)
    if concepts:
        lines.extend(_bullet(title, link, desc) for title, link, desc in concepts)
    if other:
        if concepts:
            lines.append("")
        lines.extend(f"* [{name}]({name})" for name in other)
    if not lines:
        return "（无）"
    return "\n".join(lines)


def _render_subdirectories(
    directory: Path, planned_directories: AbstractSet[Path] = frozenset()
) -> str:
    subdirs = _subdir_entries(directory, planned_directories)
    if not subdirs:
        return "（无）"
    return "\n".join(_bullet(name, link, desc) for name, link, desc in subdirs)


def render_index_body(
    directory: Path, planned_directories: AbstractSet[Path] = frozenset(), identities=None
) -> str:
    index_path = directory / "index.md"
    existing = {"阅读顺序": "", "关联索引": ""}
    if index_path.is_file():
        _, body = okf_lib.parse_frontmatter(index_path.read_text(encoding="utf-8"))
        existing["阅读顺序"] = _sanitize_preserved_section(_extract_section(body, "阅读顺序"))
        existing["关联索引"] = _sanitize_preserved_section(_extract_section(body, "关联索引"))

    lines = [f"# {directory.name}", ""]
    if (directory / "README.md").is_file():
        lines.extend(["目录说明见 [README.md](README.md)。", ""])
    if directory.name == "knowledge":
        # 只移除旧生成器的两条库外导航，保留用户维护的同层关联。
        stale = {
            "- 上一级索引：[../index.md](../index.md)",
            "- 上一级说明：[../README.md](../README.md)",
        }
        existing["关联索引"] = "\n".join(
            line for line in existing["关联索引"].splitlines() if line.strip() not in stale
        ).strip()

    lines.append("## 子目录")
    lines.append("")
    lines.append(_render_subdirectories(directory, planned_directories))
    lines.append("")

    lines.append("## 目录文件")
    lines.append("")
    lines.append(_render_directory_files(directory, identities))
    lines.append("")

    lines.append("## 阅读顺序")
    lines.append("")
    lines.append(existing["阅读顺序"] if existing["阅读顺序"] else "（待补充）")
    lines.append("")

    lines.append("## 关联索引")
    lines.append("")
    lines.append(existing["关联索引"] or _render_related_indexes(directory, planned_directories))
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"

def _render_okf_root_block(
    directory: Path, planned_directories: AbstractSet[Path] = frozenset(), identities=None
) -> str:
    body = render_index_body(directory, planned_directories, identities)
    lines = body.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    body_wo_h1 = "\n".join(lines).lstrip("\n").rstrip() + "\n"
    return "# OKF 渐进披露\n\n" + body_wo_h1


def _upsert_okf_block_in_index(index_path: Path, okf_block: str) -> str:
    okf_block = okf_block.rstrip() + "\n"
    okf_wrapped = (
        "<!-- okf:begin -->\n" + okf_block + "<!-- okf:end -->\n"
    )
    existing = ""
    if index_path.is_file():
        with index_path.open(encoding="utf-8", newline="") as stream:
            existing = stream.read()
    newline = "\r\n" if "\r\n" in existing else "\n"
    okf_wrapped = okf_wrapped.replace("\n", newline)
    span = okf_block_span(existing)
    if span:
        start, end = span
        return existing[:start] + okf_wrapped.rstrip("\r\n") + existing[end:]
    # Insert after metadata without normalizing any existing body bytes.
    metadata = re.match(r"\A(?:\ufeff)?---[^\S\r\n]*\r?\n.*?^(?:---|\.\.\.)[^\S\r\n]*(?:\r?\n|$)",
                        existing, re.DOTALL | re.MULTILINE)
    offset = metadata.end() if metadata else 0
    separator = newline if offset and not existing[:offset].endswith("\n") else ""
    return existing[:offset] + separator + okf_wrapped + newline + existing[offset:]


def write_index(
    directory: Path,
    bundle_root: Path,
    dry_run: bool = False,
    planned_directories: AbstractSet[Path] = frozenset(),
    identities=None,
) -> bool:
    if okf_lib.is_session_excluded(directory):
        return False
    if identities is None:
        sys.path.insert(0, str(SCRIPT_DIR.parents[2]/'scripts/tools'))
        from knowledge_validation.view import world_for_output, identity_labels
        identities=identity_labels(world_for_output(bundle_root))
    index_path = directory / "index.md"
    check_output(index_path, bundle_root)
    if okf_lib.has_session_drafts(directory) and index_path.is_file():
        return True
    if _is_bundle_root(bundle_root, directory):
        okf_block = _render_okf_root_block(directory, planned_directories, identities)
        merged = _upsert_okf_block_in_index(index_path, okf_block)
        if dry_run:
            return True
        with index_path.open("w", encoding="utf-8", newline="") as stream:
            stream.write(merged)
        return True

    existing_meta: Dict[str, object] = {}
    if index_path.is_file():
        existing_meta, _ = okf_lib.parse_frontmatter(index_path.read_text(encoding="utf-8"))
        if existing_meta:
            return True
    body = render_index_body(directory, planned_directories, identities)
    if dry_run:
        return True
    index_path.write_text(body, encoding="utf-8")
    return True


def collect_directories(
    bundle_root: Path,
    target: Optional[Path],
    recursive: bool,
) -> List[Path]:
    if target is not None:
        base = target.resolve()
        if not base.is_dir() or okf_lib.is_session_excluded(target):
            return []
        if recursive:
            return list(okf_lib.iter_bundle_directories(base))
        return [base]
    if okf_lib.is_session_excluded(bundle_root):
        return []
    if recursive:
        return list(okf_lib.iter_bundle_directories(bundle_root))
    return [bundle_root]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="生成 OKF bundle 目录 index.md（bundle 根仅更新 OKF 区块）")
    parser.add_argument("--bundle", required=True, help="bundle 名称，如 application")
    parser.add_argument(
        "--dir",
        default=None,
        help="目标目录（相对仓库根），如 application/knowledge/business",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="递归处理 bundle 或 --dir 下全部子目录",
    )
    parser.add_argument("--layer",default=None)
    parser.add_argument("--consumer-root",action="append",default=[])
    parser.add_argument("--dry-run", action="store_true", help="仅统计，不写文件")
    args = parser.parse_args(argv)

    repo = _repo_root()
    bundle_root = _bundle_root(repo, args.bundle)
    if not bundle_root.is_dir():
        print(f"error: bundle 不存在: {bundle_root}", file=sys.stderr)
        return 1

    target = (repo / args.dir) if args.dir else None
    if target is not None and not target.is_dir():
        print(f"error: 目录不存在: {target}", file=sys.stderr)
        return 1

    if okf_lib.is_session_excluded(repo / args.bundle) or (
        target is not None and okf_lib.is_session_excluded(target)
    ):
        print(f"error: 工作稿路径不生成 OKF 索引: {target or bundle_root}", file=sys.stderr)
        return 1

    directories = collect_directories(bundle_root, target, args.recursive)
    # 本轮将生成的入口也可用于导航，避免首次运行漏子目录链接。
    planned_directories = frozenset(directories)
    sys.path.insert(0, str(SCRIPT_DIR.parents[2]/'scripts/tools'))
    from knowledge_validation.view import world_for_output, identity_labels
    identities=identity_labels(world_for_output(bundle_root,args.layer,args.consumer_root))
    written = 0
    skipped = 0
    for directory in directories:
        if write_index(
            directory, bundle_root, dry_run=args.dry_run, planned_directories=planned_directories, identities=identities
        ):
            written += 1
        else:
            skipped += 1

    action = "would write" if args.dry_run else "wrote"
    print(f"{action} {written} index file(s) ({skipped} skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
