"""Publishing: changed packages, reproducible artifacts, tags and offline bundles.

Only verified changed packages are released; each package gets its own
``yyyy.MM.dd.N`` version. Nothing here pushes, tags remotes or writes global
config: it computes plans and local artifacts. Digest mismatches block before
any destination is touched, and a simulated remote failure stops writing while
keeping evidence.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from modules.platform.distribution import resolution as _resolution

PackageResolveError = _resolution.PackageResolveError

__all__ = [
    "PackageResolveError",
    "PublishingError",
    "build_offline_bundle",
    "library_approval_digest",
    "list_library_publish_points",
    "preview_publish_library",
    "publish_library",
    "publish_point",
    "release_plan",
    "select_library_publish_point",
    "simulate_destinations",
]


class PublishingError(ValueError):
    """Release input, digest or destination state is invalid."""


def _as_bytes(value) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8")
    raise TypeError("字节须为 bytes 或 str")


def release_plan(previous, packages) -> dict:
    """Return changed packages plus the full install combination.

    ``previous`` holds published version/digest (and optionally a lock).
    ``packages`` holds roots/manifests and optionally preview_root and bytes.
    Unsolvable graphs raise ``PackageResolveError`` unchanged; a byte table
    that disagrees with the selected digest raises ``ValueError`` prefixed
    with 「摘要异常:」.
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
    order = _resolution.resolve_packages(request, manifests)
    selected = _resolution.resolved_packages(request, manifests)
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
        same_version = _resolution.parse_version(published.get("version")) == \
            _resolution.parse_version(selected["version"])
    except (TypeError, ValueError):
        return True
    published_digest = str(published.get("digest") or "").strip().lower()
    selected_digest = str(selected.get("digest") or "").strip().lower()
    if not published_digest or published_digest != selected_digest:
        return True
    return not same_version


def publish_point(version: str, commit: str, source: str | None = None) -> dict[str, str]:
    """A knowledge publish point is identified by version **and** commit.

    When ``source`` is given, the point is also bound to that source.
    """
    if not str(version).strip() or not str(commit).strip():
        raise PublishingError("发布点须同时给出版本与提交")
    point = {
        "version": str(version),
        "commit": str(commit),
        "marker": f"docs-publish: version {version}",
        "identity": f"{version}@{commit}",
    }
    if source is not None and str(source).strip():
        point["source"] = str(source)
        point["identity"] = f"{source}@{version}@{commit}"
    return point


def build_offline_bundle(plan: Mapping[str, Any], sources: Mapping[str, Path],
                         output: str | Path) -> dict[str, Any]:
    """Materialize a local offline bundle from an exact plan.

    Every artifact digest is verified while copying; a mismatch aborts before
    anything is written to ``output``.
    """
    out = Path(output)
    entries: list[dict[str, Any]] = []
    for item in plan.get("releases") or []:
        name = str(item["name"])
        source = Path(sources[name])
        raw = source.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        expected = str(item.get("digest") or "").strip().lower()
        if not expected or actual != expected:
            raise PublishingError(f"摘要异常: {name}")
        entries.append({"name": name, "digest": actual, "bytes": len(raw)})
    out.mkdir(parents=True, exist_ok=True)
    index = {"version": 1, "packages": entries}
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                    encoding="utf-8")
    for item in plan.get("releases") or []:
        name = str(item["name"])
        target = out / str(item["artifact"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(sources[name]).read_bytes())
    return index


def simulate_destinations(plan: Mapping[str, Any], destinations: Sequence[str],
                          *, failing: Iterable[str] = ()) -> dict[str, Any]:
    """Dry-run destinations with a local double; a failure stops the rest.

    No real remote is contacted. Evidence of the partial state is kept.
    """
    failed = {str(name) for name in failing}
    written: list[str] = []
    stopped_at = None
    for item in plan.get("releases") or []:
        name = str(item["name"])
        if name in failed:
            stopped_at = name
            break
        written.append(name)
    return {
        "destinations": [str(d) for d in destinations],
        "written": written,
        "stopped_at": stopped_at,
        "partial": stopped_at is not None,
        "evidence": {"pending": [str(i["name"]) for i in plan.get("releases") or []]},
    }


from .library import (  # noqa: E402
    library_approval_digest,
    list_library_publish_points,
    preview_publish_library,
    publish_library,
    select_library_publish_point,
)
