"""Agent 包安装计划。只读求解，不写目标。

缺清单、依赖缺失、锁失配和制品摘要变化都在执行前失败。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from packages import PackageResolveError, _resolved_packages, resolve_packages


class InstallPlanError(ValueError):
    """安装预检或计划核对失败。"""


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
        order = resolve_packages([name], catalog)
        selected = _resolved_packages([name], catalog)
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


def _runtime_files(package_dir: Path) -> list[Path]:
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
    for path in _runtime_files(match):
        rel = path.relative_to(match).as_posix().encode()
        digest.update(b"\0" + rel + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_install_plan(source_root: str | Path, requested: list[str], *, target: str = "") -> dict:
    """生成预览计划。每个包固定版本、来源、目标路径、清单摘要与制品摘要。"""
    root = Path(source_root)
    if not requested:
        raise InstallPlanError("缺少包选择")
    try:
        order = resolve_packages(list(requested), root)
        selected = _resolved_packages(list(requested), root)
    except PackageResolveError as exc:
        raise InstallPlanError(f"依赖未解决: {exc.chain}") from exc
    except ValueError as exc:
        raise InstallPlanError(str(exc)) from exc
    records: list[dict[str, Any]] = []
    root_path = root.resolve()
    for item in selected:
        name = str(item["name"])
        record = package_record(root, name)
        source = Path(record["source"])
        try:
            source.relative_to(root_path)
        except ValueError as exc:
            raise InstallPlanError(f"包来源越界: {name}") from exc
        rel = source.relative_to(root_path).as_posix()
        if rel == ".":
            rel = ""
        target_path = f"{target.rstrip('/')}/{rel}" if target else rel
        record["target"] = target_path
        record["store_path"] = rel
        record["manifest_digest"] = item["digest"]
        record["artifact_digest"] = artifact_digest(root, str(item["digest"]), name)
        records.append(record)
    return {
        "version": 1,
        "requested": list(requested),
        "target": target,
        "source_root": str(root_path),
        "order": order,
        "packages": records,
    }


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
    current = build_install_plan(root, list(plan.get("requested") or []), target=str(plan.get("target") or ""))
    old_packages = {str(p["name"]): p for p in plan.get("packages") or []}
    current_packages = {str(p["name"]): p for p in current["packages"]}
    if set(old_packages) != set(current_packages):
        raise InstallPlanError("安装计划包集合变化")
    for name, current_item in current_packages.items():
        old = old_packages[name]
        for key in ("version", "source", "target", "manifest_digest", "artifact_digest"):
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
    return [dict(item) for item in packages if isinstance(item, dict)]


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
