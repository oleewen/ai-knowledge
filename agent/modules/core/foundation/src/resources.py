"""按清单名解析包内导出，并识别 Markdown 正文区域。

resolve_export 每次从传入的根重新扫描 modules/ 与 skills/，不缓存跨根路径。
包位置由 manifest.yaml 的 name 决定，不按固定父目录层数猜测。
导出的真实路径必须留在该清单所在目录内，且留在传入根的真实路径内；指向包外或另一安装的软链拒绝。
根上的 modules 或 skills 本身是软链时不进入。读不了的相邻清单跳过，不挡住有效包。
body_regions 保持索引脚本原有返回结构。
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml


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
        raise ExportResolveError(f"重复包名: {wanted}")
    manifest, data = matches[0]
    exports = data.get("exports") or {}
    if not isinstance(exports, dict) or export_key not in exports:
        raise ExportResolveError(f"未声明导出: {wanted}:{export_key}")
    relative = exports[export_key]
    if not isinstance(relative, str) or not relative.strip():
        raise ExportResolveError(f"导出路径无效: {wanted}:{export_key}")
    relative_path = Path(relative)
    if relative_path.is_absolute():
        raise ExportResolveError(f"导出越出包目录: {wanted}:{export_key}")
    package_dir = manifest.parent
    package_real = package_dir.resolve()
    try:
        resolved = (package_dir / relative_path).resolve(strict=True)
    except OSError as exc:
        raise ExportResolveError(f"导出不存在: {wanted}:{export_key}") from exc
    try:
        resolved.relative_to(package_real)
    except ValueError as exc:
        raise ExportResolveError(f"导出越出包目录: {wanted}:{export_key}") from exc
    try:
        resolved.relative_to(root_path.resolve())
    except ValueError as exc:
        raise ExportResolveError(f"导出越出安装根: {wanted}:{export_key}") from exc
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
            if manifest.is_file():
                yield manifest


def _load_manifest(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ExportResolveError(f"清单无法读取: {path}") from exc
    if not isinstance(data, dict):
        raise ExportResolveError(f"清单无法读取: {path}")
    return data


def body_regions(content: bytes):
    """旧路径调用者继续使用同一份 Markdown 解析实现。"""
    from importlib.util import module_from_spec, spec_from_file_location

    path = Path(__file__).resolve().parents[1] / "common/markdown/__init__.py"
    spec = spec_from_file_location("foundation_markdown", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.body_regions(content)
