"""共享集成测试支持：Bash 5、Python 和保留软链的夹具复制。"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def _candidates(env_name: str, fallbacks: tuple[str, ...]) -> list[str]:
    values = [os.environ.get(env_name, ""), *fallbacks, shutil.which("bash") or ""]
    return [value for value in values if value]


def bash5() -> str:
    candidates = _candidates("BASH5", ("/opt/homebrew/bin/bash", "/usr/local/bin/bash"))
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if not path or not os.access(path, os.X_OK):
            continue
        probe = subprocess.run([path, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True)
        if probe.returncode == 0:
            return path
    raise AssertionError("需要 Bash 5+")


def python() -> str:
    candidates = [os.environ.get("KNOWLEDGE_PYTHON", ""), os.environ.get("TEST_PYTHON", ""), "/opt/homebrew/bin/python3.12", "/opt/homebrew/bin/python3.13", "/usr/bin/python3", shutil.which("python3") or ""]
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if not path or not os.access(path, os.X_OK):
            continue
        probe = subprocess.run([path, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"], capture_output=True)
        if probe.returncode == 0:
            return path
    raise AssertionError("需要 Python 3.10+")


def copy_meta_tree(source: str | Path, destination: str | Path) -> None:
    """复制元库时保留相对软链，避免把应用/.agents 物化成真实目录。"""
    def ignore(directory, names):
        return {name for name in names
                if name == "__pycache__" or name.endswith(".pyc")
                or (name.startswith(".") and name not in {".docsconfig", ".gitignore", ".gitattributes", ".github"})}

    shutil.copytree(source, destination, symlinks=True, ignore=ignore)
