"""包发布计划。

只计算变化包的 Tag、资源包和摘要，以及依赖闭包。不写文件，不推送。
知识库发布标记仍是 docs-publish: version yyyy.MM.dd，本函数不生成该提交。
"""
from __future__ import annotations

import hashlib

from packages import PackageResolveError, _parse_version, _resolved_packages, resolve_packages


__all__ = ["PackageResolveError", "release_plan"]


def release_plan(previous, packages) -> dict:
    """返回变化包和完整安装组合。

    previous 至少含已发布包的 version 与 digest，以及可选 lock。
    packages 含 roots、manifests，可选 preview_root 与 bytes。
    依赖和区间交给 resolve_packages。无解时 PackageResolveError 原样抛出。
    给出的字节与选定摘要不一致时抛出 ValueError，文本以「摘要异常:」开头。
    """
    if not isinstance(previous, dict):
        raise TypeError("previous 须为映射")
    if not isinstance(packages, dict):
        raise TypeError("packages 须为映射")
    manifests = packages["manifests"]
    request = {"roots": list(packages.get("roots") or [])}
    preview_root = packages.get("preview_root")
    if preview_root:
        request["preview_root"] = preview_root
    lock = previous.get("lock")
    if isinstance(lock, list):
        request["lock"] = lock
    order = resolve_packages(request, manifests)
    selected = _resolved_packages(request, manifests)
    if [item["name"] for item in selected] != list(order):
        raise RuntimeError("解析顺序不一致")
    _reject_digest_mismatch(selected, packages.get("bytes") or {})
    published = previous.get("packages") or {}
    if not isinstance(published, dict):
        published = {}
    releases = [
        _release_record(item)
        for item in selected
        if _changed(item, published.get(item["name"]))
    ]
    return {"releases": releases, "combination": list(order)}


def _as_bytes(value) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8")
    raise TypeError("字节须为 bytes 或 str")


def _reject_digest_mismatch(selected: list[dict], given) -> None:
    if not isinstance(given, dict):
        raise ValueError("摘要异常: 字节表无效")
    for item in selected:
        name = item["name"]
        if name not in given:
            continue
        actual = hashlib.sha256(_as_bytes(given[name])).hexdigest()
        expected = str(item.get("digest") or "").strip().lower()
        if not expected or actual != expected:
            raise ValueError(f"摘要异常: {name}")


def _release_record(item: dict) -> dict:
    kind = str(item["kind"])
    name = str(item["name"])
    version = str(item["version"])
    if kind == "module":
        tag = f"modules/{name}/v{version}"
    elif kind == "skill":
        tag = f"skills/{name}/v{version}"
    else:
        raise ValueError(f"非法种类: {kind}")
    return {
        "name": name,
        "kind": kind,
        "version": version,
        "tag": tag,
        "artifact": f"releases/{version}/{name}",
        "digest": str(item["digest"]),
    }


def _changed(selected: dict, published) -> bool:
    if not isinstance(published, dict):
        return True
    try:
        same_version = _parse_version(published.get("version")) == _parse_version(selected["version"])
    except (TypeError, ValueError):
        return True
    published_digest = str(published.get("digest") or "").strip().lower()
    selected_digest = str(selected.get("digest") or "").strip().lower()
    if not published_digest or published_digest != selected_digest:
        return True
    return not same_version
