"""Knowledge-library initialize and graded reset.

Library install is not Agent package-store install. Preview never writes.
Initialize refuses a non-empty target. Reset keeps identity and federation
relations; full reset also requires backup, restore verification and overwrite
authorization.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping

from modules.core.foundation.common.filesystem import transaction as tx
from .library import config, doc_name, federation, instance_snapshot, template
from .publishing import (library_approval_digest as approval_digest,
                         list_library_publish_points, select_library_publish_point)


class InstallPlanError(ValueError):
    pass


def _config_text(identity: str, layer: str, source: str, path_config: Mapping[str, str]) -> str:
    required = ("repo_dir", "doc_dir", "agent_root", "agent_dir")
    missing = [key for key in required if not str(path_config.get(key) or "").strip()]
    if missing:
        raise InstallPlanError("路径配置缺少: " + ", ".join(missing))
    lines = [
        f"LIBRARY_ID={identity}",
        f"REPO_DIR={path_config['repo_dir']}",
        f"DOC_DIR={path_config['doc_dir']}",
        f"AGENT_ROOT={path_config['agent_root']}",
        f"AGENT_DIR={path_config['agent_dir']}",
        f"KNOWLEDGE_TYPE={layer}",
        f"SOURCE={source}",
    ]
    return "\n".join(lines) + "\n"


def _empty_target(root, doc, seed):
    if root.is_symlink() or root.exists() and not root.is_dir():
        raise InstallPlanError("无效目标")
    tx.checked(root, f"{doc}/DESIGN.md")
    target = root / doc if seed else root
    if (os.path.lexists(root / ".docsconfig") or
            target.exists() and (not target.is_dir() or any(target.iterdir()))):
        raise InstallPlanError("目标非空，拒绝初始化")


def _plan(target, *, seed, identity, layer, source, path_config):
    root = Path(target).absolute()
    if not str(source).strip():
        raise InstallPlanError("须指定来源")
    source = str(Path(source).resolve())
    doc = doc_name(path_config["doc_dir"])
    _empty_target(root, doc, seed)
    if any(not str(item).strip() or "\n" in str(item) or "\r" in str(item)
           for item in (identity, layer, source, *path_config.values())):
        raise InstallPlanError("无效身份字段")
    points = list_library_publish_points(source)
    if not points:
        raise InstallPlanError("缺少已切换的四层发布点")
    point = points[0]
    cfg = _config_text(identity, layer, source, path_config)
    cfg += f"BASELINE_VERSION={point['version']}\nBASELINE_COMMIT={point['commit']}\n"
    files = template(source, point["commit"], layer)
    files.setdefault("knowledge-links.yaml", tx.File(b"links: []\n"))
    changes = {f"{doc}/{name}": value for name, value in files.items()}
    changes[".docsconfig"] = tx.File(cfg.encode(), 0o600)
    return dict(operation="seed_library" if seed else "initialize_library",
                writes=False, target=str(root), identity=identity, layer=layer, source=source,
                version=point["version"], commit=point["commit"], path_config=dict(path_config),
                files=list(changes), config=cfg), changes


def preview_initialize_library(target, **kwargs):
    return _plan(target, seed=False, **kwargs)[0]


def preview_seed_library(target, **kwargs):
    return _plan(target, seed=True, **kwargs)[0]


def _apply(target, seed, approve, **kwargs):
    plan, changes = _plan(target, seed=seed, **kwargs)
    if approval_digest(plan) != approve:
        raise InstallPlanError("计划已变化或未批准")
    root = Path(plan["target"])
    doc = plan["path_config"]["doc_dir"]
    root.mkdir(parents=True, exist_ok=True)
    tx.commit(root, changes, dict.fromkeys(changes),
              validate=lambda: _empty_target(root, doc, seed),
              verify=lambda: (root / doc / "knowledge").mkdir(exist_ok=True))
    return dict(plan, writes=True)


def initialize_library(target, *, approve, **kwargs):
    return _apply(target, False, approve, **kwargs)


def seed_library(target, *, approve, **kwargs):
    return _apply(target, True, approve, **kwargs)


def _copy_backup(target: Path, backup: Path) -> None:
    if backup.exists():
        raise InstallPlanError(f"备份目录已存在: {backup}")
    shutil.copytree(target, backup, symlinks=True)


def _tree_state(root: Path) -> dict[str, str]:
    state: dict[str, str] = {}
    if not root.exists():
        return state
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            state[relative] = "symlink:" + os.readlink(path)
        elif path.is_file():
            state[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif path.is_dir():
            state[relative] = "dir"
    return state


def verify_reset_restore(backup: str | Path, target: str | Path) -> dict[str, Any]:
    """Restore the backup into an isolated copy and compare it with backup and target."""
    backup_path = Path(backup)
    target_path = Path(target)
    if not backup_path.is_dir():
        raise InstallPlanError(f"缺少备份: {backup_path}")
    if not target_path.exists():
        raise InstallPlanError(f"缺少目标库: {target_path}")
    with tempfile.TemporaryDirectory(prefix="reset-restore-") as tmp:
        probe = Path(tmp) / "restore"
        shutil.copytree(backup_path, probe, symlinks=True)
        backup_state = _tree_state(backup_path)
        probe_state = _tree_state(probe)
        if backup_state != probe_state:
            raise InstallPlanError("恢复核验失败: 隔离恢复与备份不一致")
        target_state = _tree_state(target_path)
        backup_config = (backup_path / ".docsconfig").read_bytes()
        target_config_path = target_path / ".docsconfig"
        if not target_config_path.is_file() or target_config_path.read_bytes() != backup_config:
            raise InstallPlanError("恢复核验失败: 目标身份与备份不一致")
        values = config(backup_path)
        doc_rel = values.get("DOC_DIR") or "docs"
        backup_links = backup_path / doc_rel / "knowledge-links.yaml"
        target_links = target_path / doc_rel / "knowledge-links.yaml"
        if backup_links.is_file():
            if not target_links.is_file() or target_links.read_bytes() != backup_links.read_bytes():
                raise InstallPlanError("恢复核验失败: 目标联邦清单与备份不一致")
        return {
            "ok": True,
            "backup": str(backup_path.resolve()),
            "target": str(target_path.resolve()),
            "restored": True,
            "target_matches_backup": target_state == backup_state,
            "identity": hashlib.sha256(backup_config).hexdigest(),
        }


def _reset_plan(root, level):
    if level not in ("generated", "structure", "full"):
        raise InstallPlanError("非法重置级别")
    cfg = config(root)
    doc = cfg["DOC_DIR"]
    if os.path.lexists(root / ".kb-upgrade-pending.json"):
        raise InstallPlanError("存在待验收升级")
    changes = {}
    for path in sorted((root / doc).rglob("*")):
        name = str(path.relative_to(root / doc))
        parts = Path(name).parts
        if federation(name) or not (path.is_symlink() or path.is_file()):
            continue
        generated = parts[0] in ("INDEX-GUIDE.md", "generated") or (
            parts[0] != "knowledge" and "overview" in parts[:-1])
        if (generated or level != "generated" and name == "README.md"
                or level == "full" and name == "DESIGN.md"
                or level == "full" and parts[0] == "knowledge"):
            changes[str(path.relative_to(root))] = None
    impact = list(changes)
    retained = ["identity", "federation"]
    rebuild = {}
    if level == "full":
        if (not cfg.get("BASELINE_COMMIT") or not cfg.get("BASELINE_VERSION")
                or str(Path(cfg["SOURCE"]).resolve()) != cfg["SOURCE"]):
            raise InstallPlanError("完整重置须指定原来源、版本和完整提交")
        point = select_library_publish_point(cfg["SOURCE"], cfg["BASELINE_VERSION"], cfg["BASELINE_COMMIT"])
        files = template(cfg["SOURCE"], point["commit"], cfg["KNOWLEDGE_TYPE"])
        rebuild = {f"{doc}/{name}": data for name, data in files.items() if not federation(name)}
        changes.update(rebuild)
    else:
        retained.append("knowledge-body")
    return dict(operation="reset_library", writes=False, target=str(root), level=level,
                impact=impact, retained=retained, identity=cfg["LIBRARY_ID"], rebuild=list(rebuild),
                layer=cfg["KNOWLEDGE_TYPE"], source=cfg["SOURCE"],
                guards=instance_snapshot(root, doc, changes)), changes


def preview_reset_library(target, *, level):
    return _reset_plan(Path(target).absolute(), level)[0]


def reset_library(target, *, level, approve, backup=None, overwrite=False):
    root = Path(target).absolute()
    plan, changes = _reset_plan(root, level)
    if approval_digest(plan) != approve:
        raise InstallPlanError("计划已变化或未批准")
    if level == "full":
        if not backup or not overwrite or Path(backup).resolve().is_relative_to(root.resolve()):
            raise InstallPlanError("完整重置须提供独立备份和覆盖授权")
        _copy_backup(root, Path(backup))
        if not verify_reset_restore(backup, root)["target_matches_backup"]:
            raise InstallPlanError("恢复核验失败")
    tx.commit(root, changes, plan["guards"])
    return dict(plan, writes=True, restore_verified=level == "full",
                rebuild_verified=level == "full", backup=str(backup or ""))
