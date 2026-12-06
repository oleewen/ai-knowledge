#!/usr/bin/env python3
"""Scan entity samples and emit sample-to-real-entity migration mappings."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


REQUIRED_FIELDS = (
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
STRUCTURAL_VALUE_FIELDS = {
    "type",
    "tags",
    "perspective",
    "hierarchy",
    "layer_scope",
    "level",
}
ENTITY_HEADINGS = ("关系", "跨视角", "详细说明")
SAMPLE_RE = re.compile(
    r"^(?P<prefix>[A-Z][A-Z0-9]*)-EXAMPLE(?:-(?P<suffix>[A-Za-z0-9][A-Za-z0-9-]*))?$"
)
ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+$")
KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(?:\s*(.*))?$")
MD025 = "<!-- markdownlint-disable-next-line MD025 -->"


@dataclass(frozen=True)
class Sample:
    rel: str
    stem: str
    parent: str
    prefix: str
    suffix: str | None


@dataclass
class ParsedEntity:
    keys: list[str] = field(default_factory=list)
    values: dict[str, str] = field(default_factory=dict)
    title: str = ""
    h1: str = ""
    h2: list[str] = field(default_factory=list)
    md025: bool = False
    issue: str = ""


def sample_from(stem: str, rel: str) -> Sample | None:
    match = SAMPLE_RE.fullmatch(stem)
    if not match:
        return None
    parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
    return Sample(
        rel=rel,
        stem=stem,
        parent=parent,
        prefix=match.group("prefix"),
        suffix=match.group("suffix"),
    )


def walk_tree(root: Path) -> tuple[dict[str, Path], set[str]]:
    files: dict[str, Path] = {}
    dirs: set[str] = set()
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            path = current_path / dirname
            if path.is_symlink():
                continue
            rel = path.relative_to(root).as_posix()
            dirs.add(rel)
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs
        for filename in sorted(filenames):
            path = current_path / filename
            if path.is_symlink() or not path.is_file():
                continue
            files[path.relative_to(root).as_posix()] = path
    return files, dirs


def scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def non_empty_scalar(value: str) -> str:
    value = scalar(value)
    return "" if value.lower() in {"null", "~"} else value


def tags_value(value: str, following: list[str]) -> tuple[str, ...]:
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return ()
        return tuple(scalar(part) for part in inner.split(",") if scalar(part))
    collected: list[str] = []
    for line in following:
        match = re.match(r"^\s+-\s*(.*?)\s*$", line)
        if not match:
            if line.strip() and not line.lstrip().startswith("#"):
                break
            continue
        item = scalar(match.group(1))
        if item:
            collected.append(item)
    return tuple(collected)


def parse_entity(text: str) -> ParsedEntity:
    parsed = ParsedEntity()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    body_start = 0
    if lines and lines[0].lstrip("\ufeff").strip() == "---":
        close = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if close is None:
            parsed.issue = "frontmatter 缺少结束分隔符"
            return parsed
        seen: set[str] = set()
        for index, line in enumerate(lines[1:close], start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("<<:"):
                parsed.issue = "frontmatter 含 YAML anchor/alias/merge，无法安全迁移"
                return parsed
            match = KEY_RE.match(line)
            if not match:
                continue
            key, value = match.group(1), (match.group(2) or "")
            if key in seen:
                parsed.issue = f"frontmatter 重复键: {key}"
                return parsed
            cleaned = value.strip()
            if cleaned.startswith(("&", "*")) or re.match(r"^[&*][A-Za-z0-9_-]+", cleaned):
                parsed.issue = "frontmatter 含 YAML anchor/alias/merge，无法安全迁移"
                return parsed
            seen.add(key)
            parsed.keys.append(key)
            parsed.values[key] = value
            if key == "tags":
                continue
            if key == "title":
                parsed.title = non_empty_scalar(value)
            if key == "tags":
                parsed.values[key] = value
        body_start = close + 1

    in_fence = False
    for index, line in enumerate(lines[body_start:], start=body_start):
        if re.match(r"^\s*```", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        h1 = re.match(r"^#\s+(.+?)\s*$", line)
        if h1:
            if parsed.h1:
                parsed.issue = "正文存在多个 H1"
                return parsed
            parsed.h1 = h1.group(1).strip()
            if index > 0 and lines[index - 1].strip() == MD025:
                parsed.md025 = True
            continue
        h2 = re.match(r"^##\s+(.+?)\s*$", line)
        if h2:
            parsed.h2.append(h2.group(1).strip())

    if "tags" in parsed.values:
        tag_index = next(
            (i for i, line in enumerate(lines[1:body_start], start=1) if KEY_RE.match(line) and KEY_RE.match(line).group(1) == "tags"),
            None,
        )
        following = lines[(tag_index + 1) if tag_index is not None else body_start : body_start]
        parsed.values["tags"] = "|".join(tags_value(parsed.values["tags"], following))
    return parsed


def signature(parsed: ParsedEntity) -> tuple[object, ...] | None:
    if parsed.issue:
        return None
    values = tuple((key, parsed.values.get(key, "").strip()) for key in parsed.keys if key in STRUCTURAL_VALUE_FIELDS)
    return (tuple(parsed.keys), values, bool(parsed.h1), parsed.md025, tuple(parsed.h2))


def sample_structure_issue(parsed: ParsedEntity, expected_layer: str) -> str:
    if parsed.issue:
        return parsed.issue
    missing = [field for field in REQUIRED_FIELDS if field not in parsed.keys]
    if missing:
        return f"样例缺少必填字段: {', '.join(missing)}"
    for field in ("type", "title", "timestamp", "id", "perspective", "hierarchy", "layer_scope"):
        if not non_empty_scalar(parsed.values.get(field, "")):
            return f"样例字段为空: {field}"
    if not parsed.values.get("tags", "").strip():
        return "样例字段为空: tags"
    if scalar(parsed.values.get("layer_scope", "")) != expected_layer:
        return f"样例 layer_scope 与当前层不一致: {scalar(parsed.values['layer_scope'])} != {expected_layer}"
    if not parsed.h1:
        return "样例正文缺少 H1"
    if parsed.title != parsed.h1:
        return "样例 title 与 H1 不一致"
    if not parsed.md025:
        return "样例缺少 MD025 注记"
    if tuple(parsed.h2) != ENTITY_HEADINGS:
        return "样例正文 H2 顺序必须为: 关系 / 跨视角 / 详细说明"
    return ""


def read_git_file(repo: str, revision: str, rel: str, doc_dir: str) -> str | None:
    result = subprocess.run(
        ["git", "-C", repo, "show", f"{revision}:{doc_dir}/{rel}"],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode == 0:
        return result.stdout
    message = result.stderr.strip()
    if "does not exist" in message or "exists on disk, but not in" in message:
        return None
    raise RuntimeError(f"无法读取样例快照 {revision}:{doc_dir}/{rel}: {message}")


def sample_changed(args: argparse.Namespace, sample: Sample, current_text: str) -> tuple[bool, str]:
    current = parse_entity(current_text)
    current_issue = sample_structure_issue(current, args.layer)
    if current_issue:
        return True, f"样例结构无效: {current_issue}"
    if not args.git_repo or not args.from_sha or not args.to_sha:
        return True, ""
    old_text = read_git_file(args.git_repo, args.from_sha, sample.rel, args.git_doc_dir)
    if old_text is None:
        return True, ""
    old = parse_entity(old_text)
    if old.issue:
        return True, ""
    return signature(old) != signature(current), ""


def choose_sample(samples: list[Sample], stem: str) -> tuple[Sample | None, str]:
    suffixes = sorted({sample.suffix for sample in samples if sample.suffix})
    exact = [sample for sample in samples if sample.suffix and any(stem.endswith(f"-{suffix}") for suffix in suffixes)]
    if len(exact) == 1:
        return exact[0], ""
    if len(exact) > 1:
        return None, "样例候选歧义"
    canonical = [sample for sample in samples if not sample.suffix]
    if len(canonical) == 1:
        return canonical[0], ""
    if len(canonical) > 1:
        return None, "样例候选歧义"
    if len(samples) == 1:
        return samples[0], ""
    return None, "样例候选歧义"


def is_local_entity_file(rel: str, local_files: dict[str, Path], meta_files: dict[str, Path]) -> bool:
    if rel in meta_files or not rel.startswith("knowledge/") or not rel.endswith(".md"):
        return False
    parts = rel.split("/")
    if any(part == "chapters" for part in parts[:-1]):
        return False
    stem = Path(rel).stem
    return stem not in {"README", "index"} and "EXAMPLE" not in stem


def is_local_entity_dir(rel: str, local_dirs: set[str], meta_dirs: set[str]) -> bool:
    if rel in meta_dirs or not rel.startswith("knowledge/"):
        return False
    name = rel.rsplit("/", 1)[-1]
    return "EXAMPLE" not in name


def target_block_reason(rel: str, meta: Path) -> str:
    path = meta / rel
    parsed = parse_entity(path.read_text(encoding="utf-8", errors="replace"))
    if parsed.issue:
        return parsed.issue
    stem = Path(rel).stem
    if "id" in parsed.values and non_empty_scalar(parsed.values["id"]) != stem:
        return f"id 与文件名冲突: {non_empty_scalar(parsed.values['id'])}"
    if not ID_RE.fullmatch(stem):
        return f"文件名不是合法实体 ID: {stem}"
    if parsed.title and parsed.h1 and parsed.title != parsed.h1:
        return "title 与 H1 冲突"
    if not parsed.title and not parsed.h1:
        return "缺少 title 与 H1"
    if signature(parsed) is None:
        return "实体结构无效"
    return ""


def tag_set(parsed: ParsedEntity) -> set[str]:
    return {tag for tag in parsed.values.get("tags", "").split("|") if tag}


def is_compliant(target: ParsedEntity, sample: ParsedEntity, stem: str) -> bool:
    if target.issue:
        return False
    expected_keys = tuple(sample.keys)
    if tuple(target.keys[: len(expected_keys)]) != expected_keys:
        return False
    if any(key not in target.values for key in expected_keys):
        return False
    if not target.md025 or not target.h1 or not target.title:
        return False
    if target.title != target.h1:
        return False
    if not target.values.get("description", "").strip():
        return False
    if not non_empty_scalar(target.values.get("timestamp", "")):
        return False
    if non_empty_scalar(target.values.get("id", "")) != stem:
        return False
    for key in STRUCTURAL_VALUE_FIELDS:
        if key not in sample.values:
            continue
        if key == "tags":
            if not set(tag for tag in sample.values[key].split("|") if tag) <= tag_set(target):
                return False
        elif key == "level":
            if non_empty_scalar(target.values.get(key, "")) != non_empty_scalar(sample.values[key]):
                return False
        elif non_empty_scalar(target.values.get(key, "")) != non_empty_scalar(sample.values[key]):
            return False
    return tuple(target.h2) == tuple(sample.h2) == ENTITY_HEADINGS


def block_line(samples: Iterable[Sample], entity: str, reason: str) -> str:
    sample_names = "|".join(sample.rel for sample in samples)
    return f"BLOCK\t{sample_names}\t{entity}\t{reason}"


def map_scope(
    args: argparse.Namespace,
    sample_parent: str,
    local_parent: str,
    sample_files: dict[str, dict[str, list[Sample]]],
    sample_dirs: dict[str, dict[str, list[Sample]]],
    local_files: dict[str, Path],
    local_dirs: set[str],
    meta_files: dict[str, Path],
    meta_dirs: set[str],
    file_contents: dict[str, str],
) -> tuple[list[str], list[str], list[str]]:
    aligned: list[str] = []
    compliant: list[str] = []
    blocked: list[str] = []

    for prefix, samples in sorted(sample_files.get(sample_parent, {}).items()):
        candidates = [
            rel
            for rel in local_files
            if rel.rsplit("/", 1)[0] == local_parent
            and Path(rel).stem.startswith(f"{prefix}-")
            and is_local_entity_file(rel, local_files, meta_files)
        ]
        for entity in sorted(candidates):
            selected, ambiguity = choose_sample(samples, Path(entity).stem)
            if selected is None:
                blocked.append(block_line(samples, entity, ambiguity))
                continue
            changed, issue = sample_changed(args, selected, file_contents[selected.rel])
            if issue:
                blocked.append(block_line([selected], entity, issue))
                continue
            if not changed:
                continue
            parsed_sample = parse_entity(file_contents[selected.rel])
            reason = target_block_reason(entity, Path(args.local_src))
            if reason:
                blocked.append(block_line([selected], entity, reason))
                continue
            target = parse_entity((Path(args.local_src) / entity).read_text(encoding="utf-8", errors="replace"))
            if is_compliant(target, parsed_sample, Path(entity).stem):
                compliant.append(f"COMPLIANT\t{selected.rel}\t{entity}")
                continue
            aligned.append(f"ALIGN\t{selected.rel}\t{entity}")

    for prefix, samples in sorted(sample_dirs.get(sample_parent, {}).items()):
        candidates = [
            rel
            for rel in local_dirs
            if rel.rsplit("/", 1)[0] == local_parent
            and rel.rsplit("/", 1)[-1].startswith(f"{prefix}-")
            and is_local_entity_dir(rel, local_dirs, meta_dirs)
        ]
        for entity_dir in sorted(candidates):
            selected, ambiguity = choose_sample(samples, entity_dir.rsplit("/", 1)[-1])
            if selected is None:
                child_aligned, child_compliant, child_blocked = [], [], []
                # Ambiguity is reported only when the subtree contains a mappable child.
                for sample in samples:
                    a, c, b = map_scope(
                        args,
                        sample.rel,
                        entity_dir,
                        sample_files,
                        sample_dirs,
                        local_files,
                        local_dirs,
                        meta_files,
                        meta_dirs,
                        file_contents,
                    )
                    child_aligned.extend(a)
                    child_compliant.extend(c)
                    child_blocked.extend(b)
                if child_aligned or child_compliant or child_blocked:
                    blocked.append(block_line(samples, entity_dir, ambiguity))
                continue
            child_aligned, child_compliant, child_blocked = map_scope(
                args,
                selected.rel,
                entity_dir,
                sample_files,
                sample_dirs,
                local_files,
                local_dirs,
                meta_files,
                meta_dirs,
                file_contents,
            )
            aligned.extend(child_aligned)
            compliant.extend(child_compliant)
            blocked.extend(child_blocked)

    return aligned, compliant, blocked


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--meta-src", required=True)
    parser.add_argument("--local-src", required=True)
    parser.add_argument("--layer", required=True)
    parser.add_argument("--git-repo", default="")
    parser.add_argument("--git-doc-dir", default="")
    parser.add_argument("--from-sha", default="")
    parser.add_argument("--to-sha", default="")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    meta = Path(args.meta_src)
    local = Path(args.local_src)
    meta_files, meta_dirs = walk_tree(meta)
    local_files, local_dirs = walk_tree(local)

    sample_file_groups: dict[str, dict[str, list[Sample]]] = {}
    sample_dir_groups: dict[str, dict[str, list[Sample]]] = {}
    sample_dirs_all: set[str] = set()
    file_contents: dict[str, str] = {}

    for rel, path in sorted(meta_files.items()):
        if not rel.startswith("knowledge/"):
            continue
        parts = rel.split("/")
        for index in range(2, len(parts)):
            dir_stem = parts[index - 1]
            dir_rel = "/".join(parts[:index])
            sample_dir = sample_from(dir_stem, dir_rel)
            if sample_dir:
                sample_dirs_all.add(dir_rel)
                group = sample_dir_groups.setdefault(sample_dir.parent, {}).setdefault(sample_dir.prefix, [])
                if sample_dir not in group:
                    group.append(sample_dir)
        stem = Path(rel).stem
        sample_file = sample_from(stem, rel)
        if sample_file:
            file_contents[rel] = path.read_text(encoding="utf-8", errors="replace")
            sample_file_groups.setdefault(sample_file.parent, {}).setdefault(sample_file.prefix, []).append(sample_file)

    def has_sample_ancestor(parent: str) -> bool:
        parts = parent.split("/") if parent else []
        return any("/".join(parts[:index]) in sample_dirs_all for index in range(1, len(parts) + 1))

    top_parents = {
        parent
        for parent in set(sample_file_groups) | set(sample_dir_groups)
        if not has_sample_ancestor(parent)
    }

    aligned: list[str] = []
    compliant: list[str] = []
    blocked: list[str] = []
    for parent in sorted(top_parents):
        a, c, b = map_scope(
            args,
            parent,
            parent,
            sample_file_groups,
            sample_dir_groups,
            local_files,
            local_dirs,
            meta_files,
            meta_dirs,
            file_contents,
        )
        aligned.extend(a)
        compliant.extend(c)
        blocked.extend(b)

    for line in sorted(set(aligned)):
        print(line)
    for line in sorted(set(compliant)):
        print(line)
    for line in sorted(set(blocked)):
        print(line)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR\t{exc}", file=sys.stderr)
        raise SystemExit(1)
