"""Managed local environments built from verified distribution plans."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory, mkdtemp

from . import (
    InstallPlanError, artifact_digest_of_dir, begin_transaction, build_install_plan,
    commit_transaction, rollback_transaction, runtime_files, serialize_plan,
    write_discovery, write_lock, write_ownership,
)

STATE = ".agent-install/environment.json"
METADATA = (STATE, ".agent-install/ownership.json", "manifest.lock", "platform-discovery.json")


def _inside(store: Path, relative: str) -> Path:
    child = Path(relative)
    if not child.parts or child.is_absolute() or ".." in child.parts:
        raise InstallPlanError(f"无效运行路径: {relative}")
    path = store
    for part in child.parts:
        path = path / part
        if path.is_symlink():
            raise InstallPlanError(f"受管路径含软链: {path}")
    return path


def _read_state(store: Path) -> dict:
    path = _inside(store, STATE)
    if not path.exists():
        if any(_inside(store, name).exists() for name in METADATA[1:]):
            raise InstallPlanError("已有安装记录，须使用新环境或先显式迁移归属")
        return {"version": 1, "roots": [], "packages": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1 or not isinstance(data.get("roots"), list) or not isinstance(data.get("packages"), list):
        raise InstallPlanError("无效的受管环境记录")
    return data


def _exact(item: dict) -> tuple:
    return tuple(item[key] for key in ("kind", "version", "manifest_digest", "artifact_digest", "store_path"))


def _check_installed(path: Path, record: dict, *, repair: bool) -> bool:
    """Allow repair of absent recorded files but preserve edited or unowned files."""
    expected = record["files"]
    if not path.exists():
        if repair:
            return False
        raise InstallPlanError(f"包缺失，请先修复: {record['name']}")
    if not path.is_dir():
        raise InstallPlanError(f"安装路径类型变化: {path}")
    actual = set()
    for file in path.rglob("*"):
        if file.is_symlink():
            raise InstallPlanError(f"安装路径含未授权软链: {file}")
        if file.is_file():
            relative = file.relative_to(path).as_posix()
            if relative not in expected or hashlib.sha256(file.read_bytes()).hexdigest() != expected[relative]:
                raise InstallPlanError(f"存在手改或未受管文件: {file}")
            actual.add(relative)
        elif not file.is_dir():
            raise InstallPlanError(f"安装路径含不支持的文件类型: {file}")
    if actual != set(expected):
        if repair:
            return False
        raise InstallPlanError(f"包文件缺失，请先修复: {record['name']}")
    return True


def _files(item: dict) -> dict[str, str]:
    source = Path(item["source"])
    files = {}
    for path in runtime_files(source):
        relative = path.relative_to(source).as_posix()
        _inside(source, relative)
        if not path.is_file():
            raise InstallPlanError(f"运行文件不可读: {path}")
        files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    if "manifest.yaml" not in files:
        raise InstallPlanError(f"运行包未包含清单: {item['name']}")
    return files


def _check_disjoint_paths(records: list[dict]) -> None:
    paths = [Path(item["store_path"]) for item in records]
    for index, path in enumerate(paths):
        if any(other == path or other in path.parents or path in other.parents
               for other in paths[:index]):
            raise InstallPlanError(f"包运行路径重叠: {path}")


def preview(operation: str, source: Path, store: Path, names: list[str]) -> dict:
    """Prepare a zero-write plan pinned to the active environment."""
    if operation not in {"install", "upgrade", "repair", "remove"} or not names:
        raise InstallPlanError("须指定操作和包名")
    source, store = source.resolve(), store.resolve()
    if source == store or source in store.parents or store in source.parents:
        raise InstallPlanError("来源和安装环境须互相独立")
    previous = _read_state(store)
    installed = {item["name"]: item for item in previous["packages"]}
    roots = set(previous["roots"])
    requested = set(names)
    if operation == "install":
        if requested & installed.keys():
            raise InstallPlanError("包已安装，请选择升级或修复")
        roots.update(requested)
    elif operation in {"upgrade", "repair"} and requested - installed.keys():
        raise InstallPlanError(f"未安装的包: {sorted(requested - installed.keys())}")
    elif operation == "remove":
        if (requested & installed.keys()) - roots:
            raise InstallPlanError("只能卸载显式安装的根包，共享依赖按剩余组合保留")
        roots.difference_update(requested)
    pins = {name: item["version"] for name, item in installed.items()
            if operation != "upgrade" or name not in requested}
    plan = build_install_plan(source, sorted(roots), pins=pins, canonical=True) if roots else {"packages": []}
    records = plan["packages"]
    selected = {item["name"]: item for item in records}
    changes = []
    for name, old in installed.items():
        selected_item = selected.get(name)
        if selected_item is None and operation != "remove":
            raise InstallPlanError(f"现有包退出依赖闭包: {name}，请先明确卸载范围")
        if selected_item is not None and _exact(old) != _exact(selected_item):
            if operation != "upgrade" or name not in requested:
                raise InstallPlanError(f"已安装包的锁失配: {name}")
        path = _inside(store, old["store_path"])
        complete = _check_installed(path, old, repair=operation == "repair" and name in requested)
        if not complete or (selected_item is not None and _exact(old) != _exact(selected_item)):
            changes.append(name)
    for name in selected.keys() - installed.keys():
        path = _inside(store, selected[name]["store_path"])
        if path.exists():
            raise InstallPlanError(f"安装路径已有未受管资源: {path}")
        if operation not in {"install", "upgrade"}:
            raise InstallPlanError(f"操作将引入新包: {name}")
        changes.append(name)
    removed = sorted(installed.keys() - selected.keys())
    _check_disjoint_paths([*records, *(installed[name] for name in removed)])
    for item in records:
        item["files"] = _files(item)
    return {
        "operation": operation, "source": str(source), "store": str(store),
        "requested": sorted(requested), "roots": sorted(roots), "packages": records,
        "changes": sorted(changes), "removed": removed,
        "previous": hashlib.sha256(serialize_plan(previous).encode()).hexdigest(),
    }


def approval_digest(plan: dict) -> str:
    return hashlib.sha256(serialize_plan(plan).encode()).hexdigest()


def apply(operation: str, source: Path, store: Path, names: list[str], approved: str) -> dict:
    store = store.resolve()
    first = preview(operation, source, store, names)
    if approval_digest(first) != approved:
        raise InstallPlanError("计划已变化或未批准，请重新预览")
    if not first["changes"] and not first["removed"]:
        return first
    store.mkdir(parents=True, exist_ok=True)
    metadata = _inside(store, STATE).parent
    metadata.mkdir(exist_ok=True)
    lock = metadata / "operation.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise InstallPlanError(f"环境正在修改或有中断事务: {lock}") from exc
    os.close(fd)
    backup = None
    transaction_open = False
    try:
        current = preview(operation, source, store, names)
        if current != first:
            raise InstallPlanError("计划已变化，请重新预览")
        old = {item["name"]: item for item in _read_state(store)["packages"]}
        selected = {item["name"]: item for item in current["packages"]}
        changes = current["changes"]
        removed = current["removed"]
        targets = [_inside(store, selected[name]["store_path"]) for name in changes]
        targets += [_inside(store, old[name]["store_path"]) for name in removed]
        paths = [*targets, *(_inside(store, path) for path in METADATA)]
        with TemporaryDirectory(prefix="stage-", dir=metadata) as directory:
            staging = Path(directory)
            for name in changes:
                item = selected[name]
                path = staging / item["store_path"]
                for relative in item["files"]:
                    file = path / relative
                    file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(_inside(Path(item["source"]), relative), file)
                _check_installed(path, item, repair=False)
                if artifact_digest_of_dir(path, item["manifest_digest"]) != item["artifact_digest"]:
                    raise InstallPlanError(f"暂存摘要失配: {name}")
            backup = Path(mkdtemp(prefix="backup-", dir=metadata))
            transaction_open = True
            try:
                begin_transaction(backup, paths)
            except Exception:
                shutil.rmtree(backup, ignore_errors=True)
                backup = None
                transaction_open = False
                raise
            try:
                for name in removed:
                    shutil.rmtree(_inside(store, old[name]["store_path"]))
                for name in changes:
                    item = selected[name]
                    target = _inside(store, item["store_path"])
                    if target.exists():
                        shutil.rmtree(target)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    (staging / item["store_path"]).rename(target)
                    _check_installed(target, item, repair=False)
                packages = current["packages"]
                (store / "manifest.lock").write_text(write_lock(packages), encoding="utf-8")
                write_ownership(store, {"packages": packages})
                write_discovery(store, {"packages": packages})
                (store / STATE).write_text(serialize_plan({
                    "version": 1, "roots": current["roots"], "packages": packages,
                }), encoding="utf-8")
            except Exception:
                rollback_transaction(backup)
                commit_transaction(backup)
                backup = None
                transaction_open = False
                raise
            try:
                commit_transaction(backup)
            finally:
                backup = None
                transaction_open = False
        return current
    finally:
        if not transaction_open and lock.exists():
            lock.unlink()
