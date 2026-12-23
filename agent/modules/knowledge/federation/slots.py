"""Slot naming, derivation and consistency checks.

Derived from ``docs-link.sh`` and Foundation ``slot-softlink.sh``:
slots live under ``{DOC_DIR}/{target_layer}-slots/{target_layer}-{name}`` as
readable-name symlinks to the target library's DOC_DIR. The parent must be a
real directory (or absent); a slot may only be absent or a symlink pointing at
the expected target. An occupied regular path is never overwritten.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
LAYERS = ("enterprise", "business", "system", "application")


class SlotError(ValueError):
    """Slot name, path or existing entry is invalid."""


@dataclass(frozen=True)
class SlotState:
    path: Path
    status: str            # absent | link-ok | link-mismatch | occupied
    target: str | None
    expected: Path | None

    @property
    def ok(self) -> bool:
        return self.status in ("absent", "link-ok")

    @property
    def needs_fix(self) -> bool:
        return self.status == "link-mismatch"


def validate_name(value: str) -> str:
    name = str(value or "").lower()
    if not NAME_RE.fullmatch(name):
        raise SlotError(f"非法槽位 name: {value}（仅 a-z0-9._-）")
    return name


def slots_dir(doc_root: Path, target_layer: str) -> Path:
    layer = _layer(target_layer)
    return Path(doc_root) / f"{layer}-slots"


def slot_path(doc_root: Path, target_layer: str, name: str) -> Path:
    layer = _layer(target_layer)
    return slots_dir(doc_root, layer) / f"{layer}-{validate_name(name)}"


def _layer(target_layer: str) -> str:
    if target_layer not in LAYERS:
        raise SlotError(f"非法目标层: {target_layer}")
    return target_layer


def check_parent(slot: Path) -> None:
    parent = slot.parent
    if parent.is_symlink():
        raise SlotError(f"槽位父目录不能是软链: {parent}")
    if parent.exists() and not parent.is_dir():
        raise SlotError(f"槽位父路径不是目录: {parent}")


def slot_state(slot: Path, expected_target: Path | None) -> SlotState:
    """Inspect one slot without writing anything (fail closed on conflicts)."""
    slot = Path(slot)
    check_parent(slot)
    expected = Path(expected_target).resolve() if expected_target is not None else None
    if slot.is_symlink():
        raw = os.readlink(slot)
        actual = Path(raw)
        if not actual.is_absolute():
            actual = slot.parent / actual
        actual = actual.resolve()
        if expected is not None and actual == expected:
            return SlotState(slot, "link-ok", str(actual), expected)
        return SlotState(slot, "link-mismatch", str(actual), expected)
    if slot.exists():
        return SlotState(slot, "occupied", None, expected)
    return SlotState(slot, "absent", None, expected)


def require_slot(slot: Path, expected_target: Path) -> SlotState:
    """Raise unless the slot is absent or already points at ``expected_target``."""
    state = slot_state(slot, expected_target)
    if state.status == "occupied":
        raise SlotError(f"槽位被普通文件/目录占用，保留并停止: {slot}")
    if state.status == "link-mismatch":
        raise SlotError(f"槽位指向另一目录，须先核对: {slot}")
    return state


def slot_name_conflict(other_names: set[str], name: str) -> bool:
    return validate_name(name).lower() in {str(item).lower() for item in other_names}


def ensure_slot(plan, slot: Path, target: Path) -> None:
    """Add a symlink step to a federation Plan after consistency checks."""
    state = require_slot(slot, target)
    if state.status == "link-ok":
        return
    plan.symlink(slot, str(Path(target).resolve()))


def remove_slot(plan, slot: Path, expected_target: Path | None = None) -> None:
    """Add a slot-removal step; refuse to touch non-symlinks."""
    if slot.is_symlink():
        if expected_target is not None:
            check = slot_state(slot, expected_target)
            if check.status == "link-mismatch":
                raise SlotError(f"槽位指向另一目录，保留并停止: {slot}")
        plan.symlink(slot, None)
        return
    if slot.exists():
        raise SlotError(f"槽位被普通文件/目录占用，保留并停止: {slot}")


__all__ = [
    "LAYERS",
    "NAME_RE",
    "SlotError",
    "SlotState",
    "check_parent",
    "ensure_slot",
    "remove_slot",
    "require_slot",
    "slot_name_conflict",
    "slot_path",
    "slot_state",
    "slots_dir",
    "validate_name",
]
