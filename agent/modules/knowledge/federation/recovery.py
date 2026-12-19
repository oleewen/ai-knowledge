"""Authorized resume and explicit rollback for federation operations."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from modules.knowledge.federation.operations import resume as resume_operation


class RecoveryError(ValueError):
    """Resume or rollback was refused."""


def resume(journal: str | Path, *, authorized: bool = False, dry_run: bool = False) -> Any:
    if not authorized:
        raise RecoveryError("续办须单独授权")
    return resume_operation(journal, dry_run=dry_run)


def rollback(backup: str | Path, target: str | Path, *, authorized: bool = False) -> dict[str, Any]:
    if not authorized:
        raise RecoveryError("显式回滚须单独授权")
    backup_path = Path(backup)
    target_path = Path(target)
    if not backup_path.exists():
        raise RecoveryError(f"缺少回滚备份: {backup_path}")
    if target_path.exists() or target_path.is_symlink():
        if target_path.is_dir() and not target_path.is_symlink():
            shutil.rmtree(target_path)
        else:
            target_path.unlink()
    if backup_path.is_dir():
        shutil.copytree(backup_path, target_path, symlinks=True)
    else:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_path, target_path)
    return {"writes": True, "rolled_back": True, "target": str(target_path)}


__all__ = ["RecoveryError", "resume", "rollback"]
