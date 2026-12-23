"""Public Architecture APIs: ASD/FSD validation, design snapshot and delivery."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from shutil import which
from typing import Any

from .handoff import allocation_digest, read_artifact, verify_handoff
from .labels import derive_labels

PACKAGE = Path(__file__).resolve().parent
ASD_VALIDATOR = PACKAGE / "src" / "sdx-architect" / "validate-asd.sh"
FSD_VALIDATOR = PACKAGE / "src" / "sdx-architect" / "validate-fsd.sh"


class ArchitectureError(ValueError):
    """ASD allocation, FSD coverage or validator input is invalid."""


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
    raise ArchitectureError("Architecture 校验需要 Bash 5+")


def _run_validator(script: Path, path: Path, *, strict: bool = False) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        raise ArchitectureError(f"无法读取: {path}")
    before = path.read_bytes()
    command = [_bash5(), str(script), "--file", str(path)]
    if strict:
        command.insert(-2, "--strict")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if path.read_bytes() != before:
        raise ArchitectureError("校验器修改了输入")
    return {
        "ok": completed.returncode == 0,
        "writes": False,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def validate_asd(path: Path, *, strict: bool = False) -> dict[str, Any]:
    return _run_validator(ASD_VALIDATOR, Path(path), strict=strict)


def validate_fsd(path: Path, *, strict: bool = False, baseline_path: Path | None = None) -> dict[str, Any]:
    """Validate FSD structure; with a baseline also reject source digest drift."""
    result = _run_validator(FSD_VALIDATOR, Path(path), strict=strict)
    if not result["ok"] or baseline_path is None:
        return result
    try:
        verify_handoff("FSD", Path(path), Path(baseline_path))
    except (OSError, ValueError) as exc:
        result = dict(result)
        result.update({"ok": False, "returncode": 1, "stderr": (result.get("stderr") or "") + str(exc) + "\n"})
    return result


def design_snapshot(asd_path: Path) -> dict[str, Any]:
    """Allocation snapshot for FSD writing. Downstream spec digests are excluded."""
    try:
        artifact = read_artifact(Path(asd_path), "ASD")
        digest, _pointers = allocation_digest(artifact, require_fsds=False)
    except ValueError as exc:
        raise ArchitectureError(str(exc)) from exc
    return {
        "identity": artifact.identity,
        "version": artifact.version,
        "allocation_sha256": digest,
        "status": "pending",
        "writes": False,
    }


def check_formal_delivery(asd_path: Path, baseline_path: Path) -> dict[str, Any]:
    """Formal ASD delivery requires at least one FSD covering every allocation."""
    try:
        verify_handoff("ASD", Path(asd_path), Path(baseline_path))
        artifact = read_artifact(Path(asd_path), "ASD")
        digest, fsds = allocation_digest(artifact, require_fsds=True)
    except (OSError, ValueError) as exc:
        raise ArchitectureError(str(exc)) from exc
    if not fsds:
        raise ArchitectureError(f"{artifact.identity}: 缺少 FSD，单服务同样需要 fsds 规约")
    return {
        "ready": True,
        "identity": artifact.identity,
        "allocation_sha256": digest,
        "fsds": sorted(path.stem for path in fsds),
        "writes": False,
    }


__all__ = [
    "ArchitectureError",
    "allocation_digest",
    "check_formal_delivery",
    "derive_labels",
    "design_snapshot",
    "read_artifact",
    "validate_asd",
    "validate_fsd",
    "verify_handoff",
]
