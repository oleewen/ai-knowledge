"""Installation: immutable plans, staged activation, ownership and recovery.

Preview and execution share one immutable plan; execution verifies the plan
against the source before touching the target, stages into an isolated
directory, activates, verifies, then commits. Any captured failure restores the
whole batch (files, entries, config, lock, ownership). Hand-modified target
files stop the run instead of being overwritten.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

from modules.platform.distribution import resolution as _resolution

PackageResolveError = _resolution.PackageResolveError


class InstallPlanError(ValueError):
    """安装预检或计划核对失败。"""


class TransactionError(ValueError):
    """事务快照或恢复失败。"""


@dataclass(frozen=True)
class InstallPlan:
    packages: tuple[dict[str, Any], ...]
    target: str
    source_root: str
    lock: tuple[dict[str, Any], ...]


def package_record(root: str | Path, name: str) -> dict[str, Any]:
    catalog = Path(root)
    matches = []
    for manifest in sorted(catalog.rglob("manifest.yaml")):
        if not manifest.is_file():
            continue
        raw = manifest.read_bytes()
        data = yaml.safe_load(raw.decode("utf-8")) or {}
        if isinstance(data, dict) and str(data.get("name") or "") == name:
            matches.append((manifest, data, raw))
    if not matches:
        raise InstallPlanError(f"缺少清单: {name}")
    if len(matches) > 1:
        raise InstallPlanError(f"重复包: {name}")
    manifest, data, raw = matches[0]
    kind = str(data.get("kind") or "")
    if kind not in {"module", "skill"}:
        raise InstallPlanError(f"非法种类: {name} ({kind})")
    version = str(data.get("version") or "")
    try:
        order = _resolution.resolve_packages([name], catalog)
        selected = _resolution.resolved_packages([name], catalog)
    except PackageResolveError as exc:
        raise InstallPlanError(f"依赖未解决: {exc.chain}") from exc
    except ValueError as exc:
        raise InstallPlanError(str(exc)) from exc
    record = next((item for item in selected if item["name"] == name), None)
    if record is None:
        raise InstallPlanError(f"未解析到包: {name}")
    return {
        "kind": kind,
        "name": name,
        "version": version,
        "source": str(manifest.parent.resolve()),
        "target": str(catalog),
        "digest": record["digest"],
        "lock": list(order),
    }


def runtime_files(package_dir: Path) -> list[Path]:
    includes = None
    manifest = package_dir / "manifest.yaml"
    if manifest.is_file():
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        distribution = data.get("distribution") if isinstance(data, dict) else None
        if isinstance(distribution, dict) and "include" in distribution:
            includes = distribution.get("include") or []
    candidates: list[Path] = []
    if includes is None:
        candidates = [p for p in package_dir.rglob("*") if p.is_file()]
    else:
        for item in includes:
            path = package_dir / str(item)
            if path.is_file():
                candidates.append(path)
            elif path.is_dir():
                candidates.extend(p for p in path.rglob("*") if p.is_file())
    excluded = {"README", "README.md", "readme.md", "grader.md", "test-core.sh"}
    selected = []
    for path in sorted(set(candidates)):
        rel = path.relative_to(package_dir)
        if any(part in {"tests", "evals", "__pycache__", ".pytest_cache", ".hypothesis"} for part in rel.parts):
            continue
        if path.name in excluded and rel.as_posix() != "references/README.md":
            continue
        selected.append(path)
    return selected


def artifact_digest(source_root: Path, manifest_digest: str, name: str) -> str:
    """运行包摘要：清单摘要与运行文件内容/相对路径一起纳入。"""
    catalog = source_root
    match = None
    for manifest in sorted(catalog.rglob("manifest.yaml")):
        raw = manifest.read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest_digest:
            continue
        data = yaml.safe_load(raw.decode("utf-8")) or {}
        if isinstance(data, dict) and str(data.get("name") or "") == name:
            match = manifest.parent
            break
    if match is None:
        raise InstallPlanError(f"清单失配: {name}")
    digest = hashlib.sha256(b"package\0" + manifest_digest.encode())
    for path in runtime_files(match):
        rel = path.relative_to(match).as_posix().encode()
        digest.update(b"\0" + rel + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_install_plan(
    source_root: str | Path, requested: list[str], *, target: str = "",
    pins: Mapping[str, str] | None = None, canonical: bool = False,
) -> dict:
    """Resolve exact candidate files and plan their versioned activation."""
    root = Path(source_root).resolve()
    if not requested:
        raise InstallPlanError("缺少包选择")
    try:
        candidates = _resolution.load_tree(root)
        parsed_pins = {name: _resolution.parse_version(version) for name, version in (pins or {}).items()}
        lock = _resolution.load_lock(root / "manifest.lock")
        request = {"roots": requested, "lock": lock}
        selected = _resolution.resolved_packages(request, candidates, parsed_pins)
    except PackageResolveError as exc:
        raise InstallPlanError(f"依赖未解决: {exc.chain or exc}") from exc
    except ValueError as exc:
        raise InstallPlanError(str(exc)) from exc
    by_digest = {item["digest"]: item for item in candidates}
    records = []
    for item in selected:
        name = item["name"]
        candidate = by_digest[item["digest"]]
        source = Path(candidate["manifest"]).parent.resolve()
        try:
            relative = source.relative_to(root)
        except ValueError as exc:
            raise InstallPlanError(f"包来源越界: {name}") from exc
        if canonical:
            parts = name.split("/")
            if any(not part or part in {".", ".."} or not all(
                    char.isalnum() or char in "-_." for char in part) for part in parts):
                raise InstallPlanError(f"包名不能映射到运行目录: {name}")
            relative = Path(item["kind"] + "s", *parts)
        elif not relative.parts:
            raise InstallPlanError("目录根不能同时作为包安装目标")
        rel = relative.as_posix()
        records.append({
            "kind": item["kind"],
            "name": name,
            "version": str(candidate["version"]),
            "source": str(source),
            "target": f"{target.rstrip('/')}/{rel}" if target else rel,
            "store_path": rel,
            "manifest_digest": item["digest"],
            "artifact_digest": artifact_digest_of_dir(source, item["digest"]),
        })
    plan = {
        "version": 1, "requested": list(requested), "target": target,
        "source_root": str(root), "order": [item["name"] for item in selected], "packages": records,
    }
    if pins:
        plan["pins"] = dict(pins)
    if canonical:
        plan["canonical"] = True
    return plan


def serialize_plan(plan: Mapping[str, Any]) -> str:
    return json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def load_plan(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise InstallPlanError("无效安装计划")
    return data


def validate_plan_source(plan: Mapping[str, Any], source_root: str | Path) -> None:
    """执行前重新计算并核对预览计划中的清单和制品摘要。"""
    root = Path(source_root)
    current = build_install_plan(root, list(plan.get("requested") or []), target=str(plan.get("target") or ""),
                                 pins=plan.get("pins"), canonical=plan.get("canonical", False))
    if (plan.get("version") != current["version"] or plan.get("source_root") != current["source_root"]
            or plan.get("order") != current["order"]
            or [p["name"] for p in plan.get("packages") or []] != current["order"]):
        raise InstallPlanError("安装计划版本、来源或顺序失配")
    old_packages = {str(p["name"]): p for p in plan.get("packages") or []}
    current_packages = {str(p["name"]): p for p in current["packages"]}
    if set(old_packages) != set(current_packages):
        raise InstallPlanError("安装计划包集合变化")
    for name, current_item in current_packages.items():
        old = old_packages[name]
        for key in ("version", "kind", "source", "target", "store_path", "manifest_digest", "artifact_digest"):
            if old.get(key) != current_item.get(key):
                raise InstallPlanError(f"安装计划失配: {name}:{key}")


def load_lock(path: str | Path) -> list[dict[str, Any]]:
    file = Path(path)
    if not file.is_file():
        raise InstallPlanError(f"缺少锁: {file}")
    raw = file.read_bytes()
    try:
        data = yaml.safe_load(raw.decode("utf-8")) or {}
    except (UnicodeError, yaml.YAMLError) as exc:
        raise InstallPlanError(f"锁无法解析: {file}") from exc
    if not isinstance(data, dict):
        raise InstallPlanError(f"无效锁: {file}")
    packages = data.get("packages")
    if not isinstance(packages, list):
        raise InstallPlanError(f"锁缺少 packages: {file}")
    if any(not isinstance(item, dict) or not item.get("name") for item in packages):
        raise InstallPlanError(f"无效锁条目: {file}")
    if len({item["name"] for item in packages}) != len(packages):
        raise InstallPlanError(f"锁包含重复包: {file}")
    return packages


def validate_retained_packages(store: Path, active: list[dict], plan: Mapping[str, Any]) -> None:
    """按锁中摘要定位未选包的实际清单，避免使用已变化的源码或 IDE 目标路径。"""
    versions = {p["name"]: p["version"] for p in plan["packages"]}
    retained = {p["manifest_digest"]: p["name"] for p in active if p["name"] not in versions}
    if not retained:
        return
    found = set()
    for path in store.rglob("manifest.yaml"):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        name = retained.get(hashlib.sha256(raw).hexdigest())
        if name is None:
            continue
        found.add(name)
        installed = path.parent.relative_to(store)
        for item in plan["packages"]:
            selected = Path(item["store_path"])
            if installed.is_relative_to(selected) or selected.is_relative_to(installed):
                raise InstallPlanError(f"安装目录重叠: {item['name']} ({selected}) 与已安装包 {name} ({installed})")
        dependencies = yaml.safe_load(raw).get("dependencies") or {}
        for dep, constraint in dependencies.items():
            if dep in versions and not _resolution.matches(_resolution.parse_version(versions[dep]), constraint):
                raise InstallPlanError(f"已安装包 {name} 依赖 {dep} {constraint}，不能安装 {versions[dep]}")
    missing = set(retained.values()) - found
    if missing:
        raise InstallPlanError(f"未选包清单缺失或与锁不符: {sorted(missing)}")


def validate_lock(plan: Mapping[str, Any], lock_packages: list[dict[str, Any]]) -> None:
    """锁必须精确匹配预览计划的版本、清单摘要和制品摘要。"""
    by_name = {str(item["name"]): item for item in plan.get("packages") or []}
    locked = {str(item.get("name")): item for item in lock_packages}
    if set(by_name) != set(locked):
        raise InstallPlanError("锁与安装计划包集合不匹配")
    for name, item in by_name.items():
        other = locked[name]
        if str(other.get("version")) != str(item.get("version")):
            raise InstallPlanError(f"锁版本失配: {name}")
        if str(other.get("kind")) != str(item.get("kind")):
            raise InstallPlanError(f"锁种类失配: {name}")
        expected = str(other.get("artifact_digest") or other.get("digest") or "")
        if not expected or expected != str(item.get("artifact_digest")):
            raise InstallPlanError(f"锁摘要失配: {name}")
        manifest_expected = str(other.get("manifest_digest") or "")
        if manifest_expected and manifest_expected != str(item.get("manifest_digest")):
            raise InstallPlanError(f"锁清单摘要失配: {name}")


def write_lock(packages: list[dict[str, Any]]) -> str:
    lines = ["packages:"]
    for item in packages:
        lines.extend([
            f"  - kind: {item['kind']}",
            f"    name: {item['name']}",
            f'    version: "{item["version"]}"',
            f'    digest: "{item.get("artifact_digest", item.get("digest"))}"',
            f'    manifest_digest: "{item["manifest_digest"]}"',
        ])
    return "\n".join(lines) + "\n"


# --- transaction ---

def _state(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        return {"kind": "symlink", "target": os.readlink(path)}
    if path.is_file():
        return {"kind": "file", "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "mode": path.stat().st_mode & 0o777}
    if path.is_dir():
        return {"kind": "dir"}
    return {"kind": "absent"}


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def begin_transaction(backup_dir: str | Path, paths: Iterable[str | Path]) -> Path:
    """保存路径集合的原始状态。返回事务根；中途被终止时该目录保留。"""
    backup = Path(backup_dir)
    backup.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(paths):
        path = Path(raw)
        key = str(path)
        if not key or key in seen:
            continue
        seen.add(key)
        state = _state(path)
        record = {"path": key, "index": index, **state}
        if state["kind"] == "file":
            blob = backup / "files" / str(index)
            blob.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, blob)
            record["blob"] = str(blob.relative_to(backup))
        elif state["kind"] == "dir":
            blob = backup / "trees" / str(index)
            blob.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(path, blob, symlinks=True)
            record["blob"] = str(blob.relative_to(backup))
        records.append(record)
    (backup / "manifest.json").write_text(
        json.dumps({"version": 1, "paths": records}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return backup


def rollback_transaction(backup_dir: str | Path) -> None:
    """严格按 manifest 恢复；备份缺失时报告错误而不是静默放行。"""
    backup = Path(backup_dir)
    manifest = backup / "manifest.json"
    if not manifest.is_file():
        raise TransactionError(f"事务备份缺少 manifest: {backup}")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise TransactionError("无效事务备份")
    records = data.get("paths")
    if not isinstance(records, list):
        raise TransactionError("事务备份缺少 paths")
    for record in reversed(records):
        path = Path(record["path"])
        state = _state(path)
        if state["kind"] in {"dir", "file", "symlink"}:
            _remove(path)
        original = record.get("kind")
        if original == "absent":
            _remove(path)
        elif original == "symlink":
            path.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(record["target"], path)
        elif original == "file":
            blob = backup / record["blob"]
            if not blob.is_file():
                raise TransactionError(f"事务备份文件缺失: {path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(blob, path)
            try:
                os.chmod(path, int(record.get("mode", 0o644)))
            except OSError:
                pass
        elif original == "dir":
            blob = backup / record["blob"]
            if not blob.is_dir():
                raise TransactionError(f"事务备份目录缺失: {path}")
            _remove(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(blob, path, symlinks=True)
        else:
            raise TransactionError(f"未知备份状态: {original}")


def commit_transaction(backup_dir: str | Path) -> None:
    """事务成功后才删除备份。"""
    shutil.rmtree(Path(backup_dir), ignore_errors=False)


def merge_install_records(store: Path, plan: Mapping[str, Any]) -> tuple[list[dict], dict]:
    """只合并元数据，未选的包不参与本次复制或重新求解。"""
    lock = store / "manifest.lock"
    ownership = store / ".agent-install/ownership.json"
    locked = load_lock(lock) if lock.is_file() else []
    owned = json.loads(ownership.read_text(encoding="utf-8"))["packages"] if ownership.is_file() else []
    selected = plan["packages"]
    names = {p["name"] for p in selected}

    def merge(previous):
        return [p for p in previous if p["name"] not in names] + selected

    return merge(locked), {"packages": merge(owned)}


def write_ownership(store: str | Path, plan: dict[str, Any]) -> None:
    """写入包安装归属记录，包含精确版本、来源、目标、清单/制品摘要。"""
    file = Path(store) / ".agent-install" / "ownership.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "packages": [
            {
                "name": item["name"],
                "kind": item["kind"],
                "version": item["version"],
                "source": item["source"],
                "target": item["target"],
                "manifest_digest": item["manifest_digest"],
                "artifact_digest": item["artifact_digest"],
            }
            for item in plan.get("packages", [])
        ],
    }
    file.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def write_discovery(store: str | Path, plan: dict[str, Any], agents: list[str] | None = None) -> None:
    """写入平台发现入口；入口只指向已核验的包与锁。"""
    store_path = Path(store)
    lock = store_path / "manifest.lock"
    file = store_path / "platform-discovery.json"
    payload = {
        "version": 1,
        "lock": "manifest.lock",
        "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest() if lock.is_file() else "",
        "packages": [
            {"name": item["name"], "version": item["version"], "artifact_digest": item["artifact_digest"]}
            for item in plan.get("packages", [])
        ],
        "agents": list(agents or []),
    }
    file.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def transaction_paths(store: str | Path, plan: dict[str, Any], target: str | Path = "",
                      agents: list[str] | None = None) -> list[Path]:
    store_path = Path(store)
    paths: list[Path] = [store_path / "manifest.lock", store_path / ".agent-install" / "ownership.json",
                         store_path / "platform-discovery.json"]
    for item in plan.get("packages", []):
        source = Path(item["source"])
        store_rel = Path(item.get("store_path") or source.name)
        paths.append(store_path / store_rel)
    if target:
        for agent in agents or []:
            paths.append(Path(target) / f".{agent}/modules")
            paths.append(Path(target) / f".{agent}/skills")
    return paths


# --- ownership protection and staged activation ---

def artifact_digest_of_dir(package_dir: Path, manifest_digest: str = "") -> str:
    """Runtime artifact digest for an installed directory (same formula as the plan)."""
    digest = hashlib.sha256(b"package\0" + str(manifest_digest).encode())
    for path in runtime_files(Path(package_dir)):
        rel = path.relative_to(Path(package_dir)).as_posix().encode()
        digest.update(b"\0" + rel + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def hand_modified_files(store: str | Path, plan: Mapping[str, Any]) -> list[str]:
    """Return installed packages whose bytes differ from the recorded ownership.

    A hand-modified managed package must stop the run; it is never overwritten.
    """
    store_path = Path(store)
    ownership_file = store_path / ".agent-install" / "ownership.json"
    if not ownership_file.is_file():
        return []
    recorded = json.loads(ownership_file.read_text(encoding="utf-8"))
    by_name = {str(item.get("name")): item for item in recorded.get("packages") or []}
    conflicts: list[str] = []
    for item in plan.get("packages") or []:
        name = str(item["name"])
        previous = by_name.get(name)
        if previous is None:
            continue
        target = store_path / Path(str(item.get("store_path") or Path(item["source"]).name))
        if not target.exists():
            continue
        expected = str(previous.get("artifact_digest") or "")
        if not expected:
            continue
        current = artifact_digest_of_dir(target, str(previous.get("manifest_digest") or ""))
        if current != expected:
            conflicts.append(name)
    return conflicts


def apply_plan(
    store: str | Path,
    plan: dict[str, Any],
    *,
    source_root: str | Path,
    authorized: bool = True,
    agents: list[str] | None = None,
) -> dict[str, Any]:
    """Execute an immutable plan in one batch; captured failure restores everything.

    Order: verify plan against source → protect hand-modified files → begin
    transaction → stage into an isolated directory → activate → write lock /
    ownership / discovery → verify → commit. Any exception rolls the whole
    batch back and re-raises.
    """
    if not authorized:
        raise InstallPlanError("安装需要授权")
    validate_plan_source(plan, source_root)
    store_path = Path(store)
    conflicts = hand_modified_files(store_path, plan)
    if conflicts:
        raise InstallPlanError("目标存在手改文件，拒绝覆盖: " + ", ".join(sorted(conflicts)))
    paths = transaction_paths(store_path, plan, str(plan.get("target") or ""), agents)
    backup = Path(tempfile.mkdtemp(prefix="install-txn-"))
    begin_transaction(backup, paths)
    written: list[str] = []
    try:
        staging = Path(tempfile.mkdtemp(prefix="install-stage-"))
        for item in plan.get("packages") or []:
            source = Path(item["source"])
            rel = Path(str(item.get("store_path") or source.name))
            staged = staging / rel
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, staged, dirs_exist_ok=True, symlinks=True)
            written.append(str(rel))
        for item in plan.get("packages") or []:
            source = Path(item["source"])
            rel = Path(str(item.get("store_path") or source.name))
            target = store_path / rel
            if target.exists():
                _remove(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(staging / rel, target, symlinks=True)
        (store_path / "manifest.lock").write_text(write_lock(list(plan.get("packages") or [])), encoding="utf-8")
        write_ownership(store_path, plan)
        write_discovery(store_path, plan, agents)
        commit_transaction(backup)
        shutil.rmtree(staging, ignore_errors=True)
        return {"installed": written, "lock": "manifest.lock"}
    except Exception:
        rollback_transaction(backup)
        raise


from .environment import (  # noqa: E402
    apply as apply_environment,
    approval_digest,
    preview,
)
from .library import (  # noqa: E402
    initialize_library,
    preview_initialize_library,
    preview_reset_library,
    preview_seed_library,
    reset_library,
    seed_library,
    verify_reset_restore,
)

__all__ = [
    "InstallPlan",
    "InstallPlanError",
    "PackageResolveError",
    "TransactionError",
    "apply_environment",
    "apply_plan",
    "approval_digest",
    "preview",
    "artifact_digest",
    "artifact_digest_of_dir",
    "begin_transaction",
    "build_install_plan",
    "commit_transaction",
    "hand_modified_files",
    "initialize_library",
    "load_lock",
    "load_plan",
    "package_record",
    "preview_initialize_library",
    "preview_reset_library",
    "preview_seed_library",
    "reset_library",
    "seed_library",
    "rollback_transaction",
    "runtime_files",
    "serialize_plan",
    "transaction_paths",
    "validate_lock",
    "validate_plan_source",
    "verify_reset_restore",
    "write_discovery",
    "write_lock",
    "write_ownership",
]
