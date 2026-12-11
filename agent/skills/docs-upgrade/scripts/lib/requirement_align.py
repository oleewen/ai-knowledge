#!/usr/bin/env python3
"""Map existing requirement packages to REQUIREMENT-EXAMPLE profiles."""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

MD025 = "<!-- markdownlint-disable-next-line MD025 -->"
KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(?:\s*(.*))?$")
DOC_TYPES = {"PRD", "ASD", "DSD", "TDD", "FUNCTION"}
REQUIRED_BY_TYPE = {
    "Requirement Package": ("type", "title"),
    "PRD": ("type", "title", "id", "parent", "status", "tags"),
    "ASD": ("type", "title", "id", "parent", "status", "tags"),
    "DSD": ("type", "title", "id", "parent", "status", "tags"),
    "TDD": ("type", "title", "id", "parent", "status", "tags"),
    "FUNCTION": ("type", "title", "id", "parent", "status", "tags"),
}


@dataclass
class ParsedDoc:
    keys: list[str] = field(default_factory=list)
    values: dict[str, str] = field(default_factory=dict)
    h1: str = ""
    h2: list[str] = field(default_factory=list)
    md025: bool = False
    issue: str = ""


def scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def parse_doc(text: str) -> ParsedDoc:
    parsed = ParsedDoc()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    body_start = 0
    if lines and lines[0].lstrip("\ufeff").strip() == "---":
        close = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if close is None:
            parsed.issue = "frontmatter 缺少结束分隔符"
            return parsed
        seen: set[str] = set()
        for line in lines[1:close]:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("<<:"):
                parsed.issue = "frontmatter 含 YAML anchor/alias/merge"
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
                parsed.issue = "frontmatter 含 YAML anchor/alias/merge"
                return parsed
            seen.add(key)
            parsed.keys.append(key)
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
    return parsed


def is_compliant(target: ParsedDoc, sample: ParsedDoc) -> bool:
    if target.issue or sample.issue or not target.h1 or not sample.h1:
        return False
    if sample.keys and tuple(target.keys[: len(sample.keys)]) != tuple(sample.keys):
        return False
    if any(key not in target.values for key in sample.keys):
        return False
    if sample.md025 and not target.md025:
        return False
    title = scalar(sample.values.get("title", ""))
    if title and scalar(target.values.get("title", "")) != title:
        # Title is business content; sample only requires its presence and H1 equality.
        pass
    if "title" in sample.keys:
        if not scalar(target.values.get("title", "")):
            return False
        if scalar(target.values["title"]) != target.h1:
            return False
    if sample.h2 and tuple(target.h2) != tuple(sample.h2):
        return False
    return True


def sample_issue(parsed: ParsedDoc) -> str:
    if parsed.issue:
        return parsed.issue
    if not parsed.h1:
        return "样例正文缺少 H1"
    doc_type = scalar(parsed.values.get("type", ""))
    required = REQUIRED_BY_TYPE.get(doc_type, ())
    missing = [key for key in required if key not in parsed.keys or not scalar(parsed.values.get(key, ""))]
    if missing:
        return f"样例缺少必填字段: {', '.join(missing)}"
    if doc_type in DOC_TYPES and not parsed.md025:
        return "样例缺少 MD025 注记"
    if "title" in parsed.values and scalar(parsed.values["title"]) != parsed.h1:
        return "样例 title 与 H1 不一致"
    return ""


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def real_packages(local: Path) -> list[Path]:
    root = local / "requirements"
    if not root.is_dir():
        return []
    out: list[Path] = []
    for path in sorted(root.iterdir(), key=lambda p: p.name):
        if not path.is_dir() or path.is_symlink() or "EXAMPLE" in path.name:
            continue
        if path.name.startswith("REQUIREMENT-"):
            out.append(path)
    return out


def application_samples(local: Path) -> list[tuple[str, Path]]:
    root = local / "application-slots"
    if not root.is_dir():
        return []
    out: list[tuple[str, Path]] = []
    for slot in sorted(root.iterdir(), key=lambda p: p.name):
        if not slot.name.startswith("application-"):
            continue
        target = slot.resolve() if slot.is_symlink() else slot
        sample = target / "requirements" / "REQUIREMENT-EXAMPLE"
        if sample.is_dir():
            out.append((slot.name, sample))
    return out


def meta_sample(meta: Path) -> Path | None:
    path = meta / "requirements" / "REQUIREMENT-EXAMPLE"
    return path if path.is_dir() else None


def sample_rel_prefix(sample: Path, sample_kind: str, slot_name: str, local: Path, meta: Path) -> str:
    if sample_kind == "app":
        return f"application-slots/{slot_name}/requirements/REQUIREMENT-EXAMPLE"
    return sample.relative_to(meta).as_posix()


def phase_dirs(root: Path) -> list[Path]:
    return [p for p in sorted(root.iterdir(), key=lambda p: p.name) if p.is_dir() and p.name.startswith("MVP-Phase-")]


def select_phase(sample_root: Path, phase_name: str) -> Path | None:
    phases = phase_dirs(sample_root)
    if not phases:
        return None
    exact = [p for p in phases if p.name == phase_name]
    if exact:
        return exact[0]
    if len(phases) == 1:
        return phases[0]
    return None


def typed_sample(phase: Path, prefix: str) -> tuple[Path | None, str]:
    if not phase.is_dir():
        return None, ""
    matches = [p for p in sorted(phase.iterdir(), key=lambda p: p.name) if p.is_file() and p.name.startswith(prefix + "-") and p.suffix == ".md"]
    if len(matches) > 1:
        return None, f"样例候选歧义: {prefix}"
    return (matches[0] if matches else None), ""


def mapping_for_file(real_root: Path, real: Path, sample_root: Path) -> tuple[Path | None, str]:
    rel = real.relative_to(real_root)
    parts = rel.parts
    if len(parts) == 1 and parts[0] in {"README.md", "index.md"}:
        sample = sample_root / parts[0]
        return (sample if sample.is_file() else None), ""
    if parts[0].startswith("MVP-Phase-"):
        sample_phase = select_phase(sample_root, parts[0])
        if sample_phase is None:
            return None, "样例缺少对应 MVP 阶段"
        if len(parts) == 2 and parts[1] == "index.md":
            sample = sample_phase / "index.md"
            return (sample if sample.is_file() else None), ""
        if len(parts) == 2 and parts[1].startswith(("PRD-", "ASD-", "DSD-", "TDD-")):
            prefix = parts[1].split("-", 1)[0]
            return typed_sample(sample_phase, prefix)
        if len(parts) == 3 and parts[1] == "specs" and parts[2].startswith("FUNCTION-"):
            return typed_sample(sample_phase / "specs", "FUNCTION")
    return None, ""


def emit(kind: str, sample: str, target: str, reason: str = "") -> None:
    if kind == "BLOCK":
        print(f"BLOCK\t{sample}\t{target}\t{reason}")
    else:
        print(f"{kind}\t{sample}\t{target}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--meta-src", required=True)
    parser.add_argument("--local-src", required=True)
    parser.add_argument("--layer", required=True)
    args = parser.parse_args()
    meta = Path(args.meta_src)
    local = Path(args.local_src)
    reals = real_packages(local)
    if not reals:
        return 0

    app_samples = application_samples(local)
    if app_samples:
        if len(app_samples) > 1:
            for real in reals:
                emit("BLOCK", "application-slots/*/requirements/REQUIREMENT-EXAMPLE", real.relative_to(local).as_posix(), "应用槽位需求包样例候选歧义")
            return 0
        slot_name, sample_root = app_samples[0]
        sample_prefix = sample_rel_prefix(sample_root, "app", slot_name, local, meta)
    else:
        sample_root = meta_sample(meta)
        if sample_root is None:
            return 0
        sample_prefix = sample_rel_prefix(sample_root, "meta", "", local, meta)

    for real in reals:
        real_rel = real.relative_to(local).as_posix()
        for file in sorted(real.rglob("*.md")):
            if file.is_symlink():
                continue
            sample_file, reason = mapping_for_file(real, file, sample_root)
            if reason:
                emit("BLOCK", sample_prefix, real_rel, reason)
                continue
            if sample_file is None:
                continue
            sample_doc = parse_doc(read(sample_file))
            issue = sample_issue(sample_doc)
            if issue:
                emit("BLOCK", f"{sample_prefix}/{sample_file.relative_to(sample_root).as_posix()}", file.relative_to(local).as_posix(), issue)
                continue
            target_doc = parse_doc(read(file))
            if target_doc.issue:
                emit("BLOCK", f"{sample_prefix}/{sample_file.relative_to(sample_root).as_posix()}", file.relative_to(local).as_posix(), target_doc.issue)
                continue
            sample_rel = f"{sample_prefix}/{sample_file.relative_to(sample_root).as_posix()}"
            target_rel = file.relative_to(local).as_posix()
            emit("COMPLIANT" if is_compliant(target_doc, sample_doc) else "ALIGN", sample_rel, target_rel)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # pragma: no cover - hard fail is the contract
        print(f"ERROR\t{exc}", file=sys.stderr)
        raise SystemExit(1)
