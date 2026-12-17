"""迁移矩阵与 Git 跟踪字节的核对。"""
from __future__ import annotations

import csv
import hashlib
import subprocess
from pathlib import Path


def load_rows(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _targets(row: dict[str, str]) -> list[str]:
    raw = row.get("proposed_targets") or ""
    return [part.strip() for part in raw.split("|") if part.strip()]


def _git_toplevel(root: Path) -> Path | None:
    try:
        output = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    toplevel = Path(output).resolve()
    if toplevel != root.resolve():
        return None
    return toplevel


def _tracked(root: Path) -> list[str]:
    output = subprocess.check_output(
        ["git", "-C", str(root), "ls-files", "-z"],
        text=True,
    )
    return [path for path in output.split("\0") if path]


def audit(rows: list[dict], root: str | Path) -> list[str]:
    """核对来源摘要、重复来源、缺失目标，以及仓库根上的新增跟踪文件。

    摘要失配时返回该来源路径本身。重复来源与缺失目标写入带前缀的错误字符串。
    仅当 root 自身是 Git 工作区根时，才把已跟踪且未被矩阵覆盖的同前缀路径列为新增跟踪。
    """
    root_path = Path(root)
    findings: list[str] = []
    seen_messages: set[str] = set()
    seen_sources: set[str] = set()
    sources: set[str] = set()

    def add(message: str) -> None:
        if message not in seen_messages:
            seen_messages.add(message)
            findings.append(message)

    for index, row in enumerate(rows, start=1):
        source = (row.get("source") or "").strip()
        if not source:
            add(f"缺失来源: (empty) row {index}")
            continue
        sources.add(source)
        if source in seen_sources:
            add(f"重复来源: {source}")
        else:
            seen_sources.add(source)
        path = root_path / source
        if not path.is_file():
            add(f"缺失来源: {source}")
        else:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            expected = (row.get("sha256") or "").strip()
            if digest != expected:
                add(source)
        for target in _targets(row):
            if not (root_path / target).is_file():
                add(f"缺失目标: {target}")

    if _git_toplevel(root_path) is not None and sources:
        prefixes = {source.split("/", 1)[0] for source in sources}
        for tracked in _tracked(root_path):
            prefix = tracked.split("/", 1)[0]
            if prefix in prefixes and tracked not in sources:
                add(f"新增跟踪: {tracked}")
    return findings
