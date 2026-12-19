"""Upgrade: assessment, selective plans, checkpoints and stop-write recovery.

Reuses Resolution for selection and Installation for transactions. The
knowledge publish marker is a four-layer content release point and is never
incremented or rewritten here. A failed external delegation stops writing and
keeps the original lock; nothing is retried, re-sourced or rolled back
automatically.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from modules.platform.distribution import resolution as _resolution

PackageResolveError = _resolution.PackageResolveError

COMPATIBILITY = ("direct", "migration", "incompatible", "unverified")


class UpgradeError(ValueError):
    """Upgrade assessment or execution constraint is violated."""


def upgrade_plan(installed, requested, pins=None) -> dict:
    """Return install order, the untouched publish marker and changed packages.

    ``installed`` must contain packages, publish_marker and manifests.
    ``requested`` is passed through to resolution; an unsolvable graph raises
    ``PackageResolveError`` unchanged.
    """
    manifests = installed["manifests"]
    order = _resolution.resolve_packages(requested, manifests, pins)
    selected = _resolution.resolved_packages(requested, manifests, pins)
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
        same_version = _resolution.parse_version(installed_entry.get("version")) == \
            _resolution.parse_version(selected["version"])
    except (TypeError, ValueError):
        return True
    installed_digest = str(installed_entry.get("digest") or "").strip().lower()
    selected_digest = str(selected.get("digest") or "").strip().lower()
    if not installed_digest or installed_digest != selected_digest:
        return True
    return not same_version


@dataclass(frozen=True)
class Assessment:
    name: str
    compatibility: str          # direct | migration | incompatible | unverified
    risk: str = "unknown"
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "compatibility": self.compatibility,
                "risk": self.risk, "reason": self.reason}


def assess(installed: Mapping[str, Any], selected: Sequence[Mapping[str, Any]],
           *, migrations: Mapping[str, str] | None = None,
           incompatible: Sequence[str] = ()) -> list[Assessment]:
    """Classify each selected package separately from risk.

    ``migrations`` maps package name to a declared migration id; a package
    without a recorded installed version is ``unverified``, never ``direct``.
    """
    recorded = installed.get("packages") or {}
    migration_map = dict(migrations or {})
    blocked = {str(name) for name in incompatible}
    out: list[Assessment] = []
    for item in selected:
        name = str(item["name"])
        entry = recorded.get(name)
        if name in blocked:
            out.append(Assessment(name, "incompatible", "high", "领域声明不兼容"))
            continue
        if name in migration_map:
            out.append(Assessment(name, "migration", "medium", f"需迁移: {migration_map[name]}"))
            continue
        if entry is None:
            out.append(Assessment(name, "unverified", "medium", "缺少已安装版本记录"))
            continue
        changed = _changed(dict(item), entry)
        out.append(Assessment(name, "direct", "low" if not changed else "medium",
                              "版本或摘要有变化" if changed else "无变化"))
    return out


def selective_plan(installed: Mapping[str, Any], requested: Sequence[str], *,
                   targets: Sequence[str]) -> dict[str, Any]:
    """Selective upgrade: unlock only ``targets``, keep other roots pinned.

    A pinned root is locked to its installed version using the catalog digest
    of that exact version, so unrelated packages are not upgraded.
    """
    manifests = installed["manifests"]
    installed_packages = dict(installed.get("packages") or {})
    unlocked = {str(name) for name in targets}
    pins: dict[str, tuple[int, int, int, int]] = {}
    for key, entry in installed_packages.items():
        name = str(key)
        if name in unlocked or not isinstance(entry, Mapping):
            continue
        try:
            pins[name] = _resolution.parse_version(entry.get("version"))
        except (TypeError, ValueError):
            continue
    plan = upgrade_plan({**installed, "packages": installed_packages},
                        {"roots": [str(name) for name in requested]}, pins=pins)
    plan["selected"] = _resolution.resolved_packages(
        {"roots": [str(name) for name in requested]}, manifests, pins)
    plan["pinned"] = sorted(pins)
    return plan


def delegate_external(delegate, *, state: Mapping[str, Any]) -> dict[str, Any]:
    """Run an external delegation; a failure stops writing and keeps the original lock.

    No automatic retry, re-sourcing or rollback happens here.
    """
    original_lock = state.get("lock")
    try:
        result = delegate(dict(state))
    except Exception as exc:  # stop-write on any external failure
        return {
            "status": "stopped",
            "written": False,
            "lock": original_lock,
            "error": str(exc),
            "retry": "manual",
            "rollback": "manual",
        }
    return {"status": "completed", "written": True, "lock": result.get("lock", original_lock),
            "result": result}


from .knowledge import (  # noqa: E402
    accept_library_upgrade,
    apply_library_upgrade,
    library_approval_digest,
    list_library_publish_points,
    preview_library_upgrade,
)

__all__ = [
    "Assessment",
    "COMPATIBILITY",
    "PackageResolveError",
    "UpgradeError",
    "accept_library_upgrade",
    "apply_library_upgrade",
    "assess",
    "delegate_external",
    "library_approval_digest",
    "list_library_publish_points",
    "preview_library_upgrade",
    "selective_plan",
    "upgrade_plan",
]
