"""Locate the installed Agent tree and source meta repository across layouts."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
AGENT_ROOT = SKILL_DIR.parents[1]


def _config_value(name: str) -> str | None:
    path = AGENT_ROOT / "configs"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() == name:
            return value.strip()
    return None


def _expand(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(value)))


def find_meta_root() -> Path:
    """Return the ai-knowledge source root for either source or installed layout."""
    candidates: list[Path] = []
    if AGENT_ROOT.name == "agent":
        candidates.append(AGENT_ROOT.parent)
    workspace = _config_value("WORK_SPACE")
    if workspace:
        candidates.append(_expand(workspace) / "ai-knowledge")
    for candidate in candidates:
        if (candidate / "agent").is_dir() and (
            candidate / "application" / "knowledge"
        ).is_dir():
            return candidate
    searched = ", ".join(str(candidate) for candidate in candidates) or "(none)"
    raise RuntimeError(
        "无法定位 ai-knowledge 源仓库；已检查: %s" % searched
    )


def real_agent() -> Path:
    """Return the installed Agent tree used by fixtures."""
    return AGENT_ROOT


def find_bash5() -> Path:
    """Return a Bash 5+ executable or fail with a clear diagnostic."""
    candidates = [
        os.environ.get("BASH"),
        "/opt/homebrew/bin/bash",
        "/usr/local/bin/bash",
        shutil.which("bash"),
        "/bin/bash",
    ]
    seen: set[str] = set()
    for candidate in candidates:
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        path = Path(candidate)
        if not path.is_file() or not os.access(path, os.X_OK):
            continue
        result = subprocess.run(
            [str(path), "-c", 'test "${BASH_VERSINFO[0]}" -ge 5'],
            capture_output=True,
        )
        if result.returncode == 0:
            return path
    raise RuntimeError("未找到 Bash 5+；请设置 BASH 或安装 Homebrew bash")
