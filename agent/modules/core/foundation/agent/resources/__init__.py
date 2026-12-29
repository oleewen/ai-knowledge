"""Read public exports from module and skill manifests."""
import os
from pathlib import Path

import yaml

from modules.core.development import packaging


class ExportResolveError(ValueError):
    """导出不能解析为包目录内的真实路径。"""


def resolve_export(root, package, key) -> Path:
    """返回 package 清单里 key 对应的包内真实路径。"""
    root_path = Path(root)
    wanted = str(package)
    export_key = str(key)
    matches = []
    for manifest in _iter_manifests(root_path):
        try:
            data = _load_manifest(manifest)
        except ExportResolveError:
            continue
        if str(data.get("name") or "") == wanted:
            matches.append((manifest, data))
    if not matches:
        raise ExportResolveError(f"未找到包: {wanted}")
    if len(matches) > 1:
        raise ExportResolveError(f"PACKAGE_IDENTITY_CONFLICT 重复包名: {wanted}")
    manifest, data = matches[0]
    exports = data.get("exports") or {}
    if not isinstance(exports, dict) or export_key not in exports:
        raise ExportResolveError(f"RESOURCE_NOT_DECLARED 未声明导出: {wanted}:{export_key}")
    relative = exports[export_key]
    if not isinstance(relative, str) or not relative.strip():
        raise ExportResolveError(f"导出路径无效: {wanted}:{export_key}")
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ExportResolveError(f"RESOURCE_SYMLINK_ESCAPE 导出越出包目录: {wanted}:{export_key}")
    package_dir = manifest.parent
    package_real = package_dir.resolve()
    try:
        resolved = (package_dir / relative_path).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ExportResolveError(f"RESOURCE_MISSING 导出不存在: {wanted}:{export_key}") from exc
    try:
        resolved.relative_to(package_real)
    except ValueError as exc:
        raise ExportResolveError(f"RESOURCE_SYMLINK_ESCAPE 导出越出包目录: {wanted}:{export_key}") from exc
    try:
        resolved.relative_to(root_path.resolve())
    except ValueError as exc:
        raise ExportResolveError(f"RESOURCE_SYMLINK_ESCAPE 导出越出安装根: {wanted}:{export_key}") from exc
    return resolved


def _iter_manifests(root: Path):
    for tree_name in ("modules", "skills"):
        base = root / tree_name
        if base.is_symlink() or not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            current = Path(dirpath)
            dirnames[:] = [name for name in dirnames if not (current / name).is_symlink()]
            if "manifest.yaml" not in filenames:
                continue
            manifest = current / "manifest.yaml"
            if not manifest.is_symlink() and manifest.is_file():
                yield manifest


def _load_manifest(path: Path) -> dict:
    try:
        data = packaging.parse_manifest(path.read_bytes())
        packaging.validate(data)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ExportResolveError(f"清单无法读取: {path}") from exc
    if not isinstance(data, dict):
        raise ExportResolveError(f"清单无法读取: {path}")
    return data


def verify(root, package, key, digest):
    from modules.core.foundation.common.filesystem import snapshot

    path = resolve_export(root, package, key)
    actual = snapshot(Path(root).resolve(), path.relative_to(Path(root).resolve()))
    if actual.digest != digest:
        raise ExportResolveError("RESOURCE_DIGEST_MISMATCH")
    return path
