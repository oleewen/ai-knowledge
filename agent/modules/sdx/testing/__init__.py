"""Public Testing APIs: TDS validation and declared coverage layers."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from shutil import which
from typing import Any

PACKAGE = Path(__file__).resolve().parent
VALIDATOR = PACKAGE / "src" / "sdx-test" / "validate-test.sh"


class TestingError(ValueError):
    """TDS input is missing or unreadable."""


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
    raise TestingError("校验需要 Bash 5+")


def validate(path: Path, *, strict: bool = False) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise TestingError(f"无法读取: {path}")
    before = path.read_bytes()
    command = [_bash5(), str(VALIDATOR), "--file", str(path)]
    if strict:
        command.insert(-2, "--strict")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if path.read_bytes() != before:
        raise TestingError("校验器修改了输入")
    return {
        "ok": completed.returncode == 0,
        "writes": False,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def coverage_scope(
    *,
    has_prd: bool,
    has_asd: bool = False,
    has_fsd: bool = False,
    has_dsd: bool = False,
    has_function: bool | None = None,
) -> dict[str, Any]:
    """Declare coverage layers from available inputs. Does not execute tests."""
    if not has_prd:
        raise TestingError("测试设计须有 PRD")
    layers = ["requirement"]
    blind_spots: list[str] = []
    if has_dsd:
        layers.append("design")
    else:
        blind_spots.append("缺少详设，实现细节未验证")
    if has_asd:
        layers.append("architecture")
    if has_fsd or has_function:
        layers.append("fsd")
    if not has_dsd:
        layers = ["requirement"]
    return {
        "layers": layers,
        "blind_spots": blind_spots,
        "execution": "not-run",
        "release_permission": False,
        "writes": False,
    }


__all__ = ["TestingError", "coverage_scope", "validate"]
