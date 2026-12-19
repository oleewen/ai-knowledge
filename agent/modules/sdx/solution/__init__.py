"""Public Solution validate API."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from shutil import which
from typing import Any

PACKAGE = Path(__file__).resolve().parent
VALIDATOR = PACKAGE / "src/sdx-solution/validate-solution.sh"


class SolutionError(ValueError):
    """Validator input is missing or unreadable."""


def _bash5() -> str:
    for candidate in (os.environ.get("BASH"), "/opt/homebrew/bin/bash", "/usr/local/bin/bash", "bash"):
        if not candidate:
            continue
        path = Path(candidate)
        if not path.is_file():
            found = which(candidate)
            if not found:
                continue
            path = Path(found)
        try:
            probe = subprocess.run([str(path), "-c", "((BASH_VERSINFO[0] >= 5))"], check=False)
        except OSError:
            continue
        if probe.returncode == 0:
            return str(path)
    raise SolutionError("校验需要 Bash 5+")


def validate(path: Path, *, strict: bool = False) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise SolutionError(f"无法读取: {path}")
    before = path.read_bytes()
    command = [_bash5(), str(VALIDATOR), "--file", str(path)]
    if strict:
        command.insert(-2, "--strict")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if path.read_bytes() != before:
        raise SolutionError("校验器修改了输入")
    return {
        "ok": completed.returncode == 0,
        "writes": False,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


__all__ = ["SolutionError", "validate"]
