#!/usr/bin/env python3
"""Derive FSD ownership labels from registered APP/MS entities.

The output is intentionally ephemeral. No static business slug list is
maintained by the validators; labels are computed from the currently
resolved local/federated knowledge graph.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from modules.knowledge.federation._context import Snapshot, resolve
from modules.knowledge.federation.topology import World

_LABEL_RE = re.compile(r"^[a-z0-9_-]+$")


def _slug(entity_id: str) -> str:
    """Convert APP-/MS- entity names to the filename slug form."""
    local = entity_id.rsplit("/", 1)[-1]
    local = re.sub(r"^(?:APP|MS)-", "", local, flags=re.IGNORECASE)
    return local.lower().replace("_", "-")


def _add_label(labels: dict[str, set[str]], label: str, owner: str) -> None:
    if not label or not _LABEL_RE.fullmatch(label):
        raise ValueError(f"派生标签非法: {label!r} (来源 {owner})")
    labels.setdefault(label, set()).add(owner)


def _record_identity(row: dict) -> tuple[str, str] | None:
    meta = row.get("meta")
    if not isinstance(meta, dict):
        return None
    nested = meta.get("ontology")
    values = nested if isinstance(nested, dict) else meta
    identity = values.get("id")
    hierarchy = values.get("hierarchy")
    if not isinstance(identity, str):
        identity = row.get("id")
    if not isinstance(identity, str) or not identity:
        return None
    if not isinstance(hierarchy, str):
        local = identity.rsplit("/", 1)[-1]
        hierarchy = local.split("-", 1)[0]
    local = identity.rsplit("/", 1)[-1]
    path = row.get("path")
    if path is None or Path(path).stem != local:
        return None
    if hierarchy not in ("APP", "MS"):
        return None
    if hierarchy == "APP" and "/" in identity:
        return None
    if hierarchy == "MS" and ("/" not in identity or not identity.split("/", 1)[1].startswith("MS-")):
        return None
    return identity, hierarchy


def derive_labels(doc_root: Path) -> list[str]:
    doc_root = Path(doc_root).resolve()
    snapshot = Snapshot()
    cfg = next((p / ".docsconfig" for p in (doc_root, *doc_root.parents) if (p / ".docsconfig").is_file()), None)
    try:
        context = resolve(doc_root, bundle=str(doc_root), snapshot=snapshot)
        root = Path(context["bundle"])
        world = World(root, context["layer"], snapshot=snapshot)
        if world.issues:
            details = "; ".join(item["evidence"] for item in world.issues)
            raise ValueError(f"无法派生 FSD 归属标签: {details}")
    except ValueError:
        # Only a truly standalone document tree may use the lightweight scan.
        # A present but invalid .docsconfig is an operational error, not an
        # invitation to silently emit an incomplete label set.
        if cfg is not None:
            raise
        layers = {"enterprise", "business", "system", "application"}
        context = {"bundle": str(doc_root), "layer": doc_root.name if doc_root.name in layers else "application"}
        root = doc_root if (doc_root / "knowledge").is_dir() else next(
            (parent for parent in (doc_root, *doc_root.parents) if (parent / "knowledge").is_dir()),
            doc_root,
        )
        world = None

    apps: dict[str, dict] = {}
    ms_rows: list[dict] = []
    records = world.records if world is not None else []
    if world is None:
        # Lightweight fallback for standalone document fixtures: read APP/MS
        # identities from Markdown ontology metadata without requiring .docsconfig.
        import os
        for current, dirs, filenames in os.walk(root):
            dirs[:] = [name for name in dirs if not name.startswith(".")]
            for name in sorted(filenames):
                if not name.endswith(".md"):
                    continue
                path = Path(current) / name
                try:
                    text = path.read_text(encoding="utf-8-sig")
                except OSError:
                    continue
                match = re.search(r"(?:^|\n)ontology:\s*\n((?:  [^\n]+\n?)+)", text)
                if not match:
                    continue
                block = match.group(1)
                identity = re.search(r"^  id:\s*[\"']?([^\"'\n]+)", block, re.M)
                hierarchy = re.search(r"^  hierarchy:\s*[\"']?([^\"'\n]+)", block, re.M)
                if not identity or not hierarchy or hierarchy.group(1).strip() not in ("APP", "MS"):
                    continue
                value = identity.group(1).strip().strip('"\'')
                if Path(name).stem != value.rsplit("/", 1)[-1]:
                    continue
                records.append({"id": value, "path": str(path), "meta": {"ontology": {"id": value, "hierarchy": hierarchy.group(1).strip()}}})
    for row in records:
        record = _record_identity(row)
        if record is None:
            continue
        identity, hierarchy = record
        if hierarchy == "APP":
            apps[identity] = row
        else:
            ms_rows.append(row)

    labels: dict[str, set[str]] = {}
    for app_id in sorted(apps):
        _add_label(labels, _slug(app_id), app_id)

    for row in sorted(ms_rows, key=lambda item: str(item.get("id"))):
        full_id = str(row["id"])
        app_id, _ms_id = full_id.split("/", 1)
        if app_id not in apps:
            continue
        app_slug = _slug(app_id)
        ms_slug = _slug(_ms_id)
        if ms_slug == app_slug:
            label = app_slug
        elif ms_slug.startswith(app_slug + "-"):
            label = app_slug + ms_slug[len(app_slug):]
        else:
            label = f"{app_slug}-{ms_slug}"
        _add_label(labels, label, app_id)

    conflicts = {
        label: owners
        for label, owners in labels.items()
        if len(owners) > 1
    }
    if conflicts:
        rendered = ", ".join(
            f"{label}={sorted(owners)}" for label, owners in sorted(conflicts.items())
        )
        raise ValueError(f"FSD 归属标签存在冲突: {rendered}")
    if snapshot.changed():
        raise ValueError("派生标签时知识来源发生变化")
    return sorted(labels)


def _write_lines(values: Iterable[str]) -> None:
    for value in values:
        print(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从已登记 APP/MS 实体派生 FSD 归属标签")
    parser.add_argument("--docs-dir", required=True, help="目标文档根目录")
    args = parser.parse_args(argv)
    try:
        labels = derive_labels(Path(args.docs_dir).expanduser().resolve())
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    _write_lines(labels)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
