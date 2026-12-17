"""包升级计划。

知识库发布标记是四层内容发布点，正式 subject 为 `docs-publish: version yyyy.MM.dd`。
本函数不写文件，不递增发布标记，也不把包版本写成知识库 version。
"""
from __future__ import annotations

from packages import PackageResolveError, _parse_version, _resolved_packages, resolve_packages


__all__ = ["PackageResolveError", "upgrade_plan"]


def upgrade_plan(installed, requested) -> dict:
    """返回安装顺序、原样发布标记，以及版本或摘要有变化的包。

    installed 至少含 packages、publish_marker、manifests。
    requested 原样交给 resolve_packages。无解时 PackageResolveError 原样抛出。
    """
    manifests = installed["manifests"]
    order = resolve_packages(requested, manifests)
    selected = _resolved_packages(requested, manifests)
    if [item["name"] for item in selected] != list(order):
        raise RuntimeError("解析顺序不一致")
    installed_packages = installed.get("packages") or {}
    changes = [
        {"name": item["name"], "version": item["version"], "digest": item["digest"]}
        for item in selected
        if _changed(item, installed_packages.get(item["name"]))
    ]
    return {
        "packages": list(order),
        "publish_marker": installed["publish_marker"],
        "changes": changes,
    }


def _changed(selected: dict, installed_entry) -> bool:
    if not isinstance(installed_entry, dict):
        return True
    try:
        same_version = _parse_version(installed_entry.get("version")) == _parse_version(selected["version"])
    except (TypeError, ValueError):
        return True
    installed_digest = str(installed_entry.get("digest") or "").strip().lower()
    selected_digest = str(selected.get("digest") or "").strip().lower()
    if not installed_digest or installed_digest != selected_digest:
        return True
    return not same_version
