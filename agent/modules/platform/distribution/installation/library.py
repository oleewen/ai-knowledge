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

from . import InstallPlanError, approval_digest, serialize_plan

LAYERS = ("application", "system", "business", "enterprise", "meta")
RESET_LEVELS = ("generated", "structure", "full")
IDENTITY_KEYS = ("LIBRARY_ID", "KNOWLEDGE_TYPE", "SOURCE")
PROTECTED_NAMES = {".docsconfig", "knowledge-links.yaml"}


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


def _read_config(target: Path) -> dict[str, str]:
    path = Path(target) / ".docsconfig"
    if not path.is_file():
        raise InstallPlanError("缺少 .docsconfig")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def _doc_dir(target: Path, config: Mapping[str, str] | None = None) -> Path:
    values = dict(config or _read_config(target))
    doc_dir = values.get("DOC_DIR") or "docs"
    return Path(target) / doc_dir


def _non_empty(target: Path) -> bool:
    if not target.exists():
        return False
    if not target.is_dir():
        return True
    return any(target.iterdir())


def _layer_dirname(layer: str) -> str:
    return "enterprise" if layer == "meta" else layer


def _layer_template(source: str | Path, layer: str) -> Path:
    root = Path(source) / _layer_dirname(layer)
    if not root.is_dir():
        raise InstallPlanError(f"来源缺少层级模板: {root}")
    return root


def _template_files(template: Path, doc_dir: str) -> list[str]:
    files = [".docsconfig"]
    for path in sorted(template.rglob("*")):
        if path.is_file() or path.is_symlink():
            files.append(f"{doc_dir}/{path.relative_to(template).as_posix()}")
    if f"{doc_dir}/knowledge-links.yaml" not in files:
        files.append(f"{doc_dir}/knowledge-links.yaml")
    return files


def _copy_layer(template: Path, doc: Path) -> None:
    doc.mkdir(parents=True, exist_ok=True)
    for path in template.rglob("*"):
        relative = path.relative_to(template)
        dest = doc / relative
        if path.is_symlink():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() or dest.is_symlink():
                dest.unlink()
            dest.symlink_to(os.readlink(path))
        elif path.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
        elif path.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
    (doc / "knowledge").mkdir(exist_ok=True)
    links = doc / "knowledge-links.yaml"
    if not links.is_file():
        links.write_text("links: []\n", encoding="utf-8")


def preview_initialize_library(
    target: str | Path,
    *,
    identity: str,
    layer: str,
    source: str,
    path_config: Mapping[str, str],
) -> dict[str, Any]:
    """Zero-write initialize plan. Non-empty targets are refused."""
    root = Path(target)
    if not str(identity).strip() or not str(source).strip():
        raise InstallPlanError("初始化须提供身份和来源")
    if layer not in LAYERS:
        raise InstallPlanError(f"非法层级: {layer}")
    if _non_empty(root):
        raise InstallPlanError("目标非空，拒绝初始化；重置须单独授权")
    template = _layer_template(source, layer)
    config = _config_text(identity, layer, source, path_config)
    doc_dir = str(path_config["doc_dir"])
    return {
        "operation": "initialize_library",
        "writes": False,
        "target": str(root),
        "identity": identity,
        "layer": layer,
        "source": source,
        "path_config": dict(path_config),
        "template": str(template),
        "files": _template_files(template, doc_dir),
        "config": config,
    }


def initialize_library(
    target: str | Path,
    *,
    identity: str,
    layer: str,
    source: str,
    path_config: Mapping[str, str],
    approve: str,
) -> dict[str, Any]:
    plan = preview_initialize_library(
        target, identity=identity, layer=layer, source=source, path_config=path_config)
    if approval_digest(plan) != approve:
        raise InstallPlanError("计划已变化或未批准，请重新预览")
    root = Path(target)
    if _non_empty(root):
        raise InstallPlanError("目标非空，拒绝初始化；重置须单独授权")
    doc = root / str(path_config["doc_dir"])
    _copy_layer(Path(plan["template"]), doc)
    (root / ".docsconfig").write_text(plan["config"], encoding="utf-8")
    result = dict(plan)
    result["writes"] = True
    return result


def _seed_blocked(root: Path, doc_dir: str) -> None:
    if (root / ".docsconfig").exists():
        raise InstallPlanError("目标已初始化，拒绝重复写入")
    doc = root / doc_dir
    if doc.exists() and (not doc.is_dir() or any(doc.iterdir())):
        raise InstallPlanError("文档目录非空，拒绝初始化")


def preview_seed_library(
    target: str | Path,
    *,
    identity: str,
    layer: str,
    source: str,
    path_config: Mapping[str, str],
) -> dict[str, Any]:
    """Zero-write seed plan for an existing repository. Keeps unrelated files."""
    root = Path(target)
    if not str(identity).strip() or not str(source).strip():
        raise InstallPlanError("初始化须提供身份和来源")
    if layer not in LAYERS:
        raise InstallPlanError(f"非法层级: {layer}")
    if root.exists() and not root.is_dir():
        raise InstallPlanError("目标不是目录")
    doc_dir = str(path_config["doc_dir"])
    _seed_blocked(root, doc_dir)
    template = _layer_template(source, layer)
    config = _config_text(identity, layer, source, path_config)
    return {
        "operation": "seed_library",
        "writes": False,
        "target": str(root),
        "identity": identity,
        "layer": layer,
        "source": source,
        "path_config": dict(path_config),
        "template": str(template),
        "files": _template_files(template, doc_dir),
        "config": config,
    }


def seed_library(
    target: str | Path,
    *,
    identity: str,
    layer: str,
    source: str,
    path_config: Mapping[str, str],
    approve: str,
) -> dict[str, Any]:
    plan = preview_seed_library(
        target, identity=identity, layer=layer, source=source, path_config=path_config)
    if approval_digest(plan) != approve:
        raise InstallPlanError("计划已变化或未批准，请重新预览")
    root = Path(target)
    _seed_blocked(root, str(path_config["doc_dir"]))
    root.mkdir(parents=True, exist_ok=True)
    doc = root / str(path_config["doc_dir"])
    _copy_layer(Path(plan["template"]), doc)
    (root / ".docsconfig").write_text(plan["config"], encoding="utf-8")
    result = dict(plan)
    result["writes"] = True
    return result


def _is_slot(path: Path, doc: Path) -> bool:
    try:
        relative = path.relative_to(doc)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0].endswith("-slots")


def _generated_paths(doc: Path) -> list[Path]:
    found: list[Path] = []
    index = doc / "INDEX-GUIDE.md"
    if index.exists() or index.is_symlink():
        found.append(index)
    generated = doc / "generated"
    if generated.exists():
        found.append(generated)
    for path in doc.rglob("overview"):
        if path.is_dir() and not _is_slot(path, doc):
            found.append(path)
    return found


def _structure_paths(doc: Path) -> list[Path]:
    found = []
    for name in ("README.md", "DESIGN.md"):
        path = doc / name
        if path.exists() or path.is_symlink():
            found.append(path)
    return found


def _retained(level: str) -> list[str]:
    items = ["identity", "federation"]
    if level != "full":
        items.append("knowledge-body")
    return items


def preview_reset_library(target: str | Path, *, level: str) -> dict[str, Any]:
    if level not in RESET_LEVELS:
        raise InstallPlanError(f"非法重置级别: {level}")
    root = Path(target)
    config = _read_config(root)
    doc = _doc_dir(root, config)
    impact: list[str] = []
    if level in {"generated", "structure", "full"}:
        impact.extend(str(path.relative_to(root)) for path in _generated_paths(doc))
    if level in {"structure", "full"}:
        impact.extend(str(path.relative_to(root)) for path in _structure_paths(doc))
    rebuild: list[str] = []
    if level == "full":
        knowledge = doc / "knowledge"
        if knowledge.exists():
            impact.append(str(knowledge.relative_to(root)))
        template = _layer_template(config.get("SOURCE") or "", config.get("KNOWLEDGE_TYPE") or "")
        rebuild = _template_files(template, doc.relative_to(root).as_posix())
        rebuild = [item for item in rebuild if item != ".docsconfig"]
    return {
        "operation": "reset_library",
        "writes": False,
        "target": str(root.resolve()),
        "level": level,
        "impact": impact,
        "rebuild": rebuild,
        "retained": _retained(level),
        "identity": config.get("LIBRARY_ID", ""),
        "source": config.get("SOURCE", ""),
        "layer": config.get("KNOWLEDGE_TYPE", ""),
    }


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
        config = _read_config(backup_path)
        doc_rel = config.get("DOC_DIR") or "docs"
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


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _rebuild_verified(doc: Path, template: Path) -> bool:
    for path in template.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(template)
        if relative.as_posix() == "knowledge-links.yaml":
            continue
        dest = doc / relative
        if not dest.is_file() or dest.read_bytes() != path.read_bytes():
            return False
    return (doc / "DESIGN.md").is_file()


def reset_library(
    target: str | Path,
    *,
    level: str,
    approve: str,
    backup: str | Path | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    plan = preview_reset_library(target, level=level)
    if approval_digest(plan) != approve:
        raise InstallPlanError("计划已变化或未批准，请重新预览")
    root = Path(target)
    config = _read_config(root)
    doc = _doc_dir(root, config)
    restore_verified = False
    rebuild_verified = False
    if level == "full":
        if backup is None:
            raise InstallPlanError("完整重置须提供备份")
        if not overwrite:
            raise InstallPlanError("完整重置须单独覆盖授权")
        backup_path = Path(backup)
        _copy_backup(root, backup_path)
        verified = verify_reset_restore(backup_path, root)
        restore_verified = bool(verified["ok"] and verified["target_matches_backup"])
        if not restore_verified:
            raise InstallPlanError("完整重置恢复核验失败")
    identity_text = (root / ".docsconfig").read_text(encoding="utf-8")
    links_path = doc / "knowledge-links.yaml"
    links_text = links_path.read_text(encoding="utf-8") if links_path.is_file() else "links: []\n"
    slot_dirs = [path for path in doc.iterdir() if path.name.endswith("-slots")] if doc.is_dir() else []
    slot_snapshot = {path.name: path for path in slot_dirs}
    for relative in plan["impact"]:
        path = root / relative
        if path.name in PROTECTED_NAMES or _is_slot(path, doc):
            continue
        if path.exists() or path.is_symlink():
            _remove(path)
    (root / ".docsconfig").write_text(identity_text, encoding="utf-8")
    doc.mkdir(parents=True, exist_ok=True)
    if level == "full":
        template = _layer_template(config.get("SOURCE") or "", config.get("KNOWLEDGE_TYPE") or "")
        _copy_layer(template, doc)
        rebuild_verified = _rebuild_verified(doc, template)
        if not rebuild_verified:
            raise InstallPlanError("完整重置重建复验失败")
    links_path.write_text(links_text, encoding="utf-8")
    for name, path in slot_snapshot.items():
        if not (doc / name).exists():
            raise InstallPlanError(f"联邦槽位丢失: {name}")
    result = dict(plan)
    result["writes"] = True
    result["restore_verified"] = restore_verified
    result["rebuild_verified"] = rebuild_verified
    result["backup"] = str(backup) if backup else ""
    return result


def library_approval_digest(plan: Mapping[str, Any]) -> str:
    return hashlib.sha256(serialize_plan(dict(plan)).encode()).hexdigest()
