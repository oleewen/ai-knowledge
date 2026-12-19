"""Public Design APIs: DSD validation and read-only FUNCTION consumption."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from shutil import which
from typing import Any

from modules.sdx.architecture.handoff import verify_handoff

PACKAGE = Path(__file__).resolve().parent
VALIDATOR = PACKAGE / "src" / "sdx-design" / "validate-dsd.sh"


class DesignError(ValueError):
    """DSD input or required FUNCTION consumption is invalid."""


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
    raise DesignError("校验需要 Bash 5+")


def validate(path: Path, *, strict: bool = False) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise DesignError(f"无法读取: {path}")
    before = path.read_bytes()
    command = [_bash5(), str(VALIDATOR), "--file", str(path)]
    if strict:
        command.insert(-2, "--strict")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if path.read_bytes() != before:
        raise DesignError("校验器修改了输入")
    return {
        "ok": completed.returncode == 0,
        "writes": False,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def consume_specs(dsd_path: Path, baseline_path: Path) -> dict[str, Any]:
    """Formal detailed design consumes verified FUNCTION originals. Missing specs block."""
    dsd_path = Path(dsd_path)
    before = dsd_path.read_bytes() if dsd_path.is_file() else None
    try:
        verify_handoff("DSD", dsd_path, Path(baseline_path))
    except ValueError as exc:
        raise DesignError(str(exc)) from exc
    if before is not None and dsd_path.read_bytes() != before:
        raise DesignError("规约消费修改了详设输入")
    return {"ok": True, "writes": False, "identity": dsd_path.stem}


__all__ = ["DesignError", "consume_specs", "validate"]
