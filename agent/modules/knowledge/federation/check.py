"""Read-only federation view and check. Check never repairs slots or manifests."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from modules.knowledge.federation import slots
from modules.knowledge.federation.manifest import read as read_manifest
from modules.knowledge.federation.links import resolve_link_path


CHILD_LAYER = {
    "enterprise": "business",
    "business": "system",
    "system": "application",
}


def _layer(doc: Path) -> str:
    for parent in (doc, *doc.parents):
        config = parent / ".docsconfig"
        if config.is_file():
            for line in config.read_text(encoding="utf-8").splitlines():
                if line.startswith("KNOWLEDGE_TYPE="):
                    value = line.split("=", 1)[1].strip()
                    return "enterprise" if value == "meta" else value
    for name in CHILD_LAYER.values():
        if (doc / f"{name}-slots").exists():
            return {value: key for key, value in CHILD_LAYER.items()}[name]
    return ""


def view(doc: str | Path) -> dict[str, Any]:
    root = Path(doc)
    entries = read_manifest(root / "knowledge-links.yaml", maintenance=True)
    return {"writes": False, "repaired": False, "doc": str(root), "entries": entries}


def check(doc: str | Path, target: str | None = None) -> dict[str, Any]:
    """Inspect registered children and slots. Never writes or repairs."""
    root = Path(doc)
    viewed = view(root)
    findings: list[dict[str, str]] = []
    layer = _layer(root)
    child_layer = CHILD_LAYER.get(layer, "")
    children = [item for item in viewed["entries"] if item.get("type") == "child"]
    if target:
        children = [
            item for item in children
            if target in {item.get("name"), item.get("path"), item.get("repository")}
        ]
    for entry in children:
        name = str(entry.get("name") or "")
        expected = None
        try:
            base = resolve_link_path(root, str(entry.get("path") or ""))
            expected = (base / str(entry.get("dir") or "docs")).resolve()
        except (OSError, ValueError) as exc:
            findings.append({"name": name, "status": "unresolved", "detail": str(exc)})
            continue
        if not child_layer:
            # Fall back to any existing slot named for this child.
            matches = list(root.glob(f"*-slots/*-{name}"))
            if not matches:
                findings.append({"name": name, "status": "absent", "detail": "缺少槽位"})
                continue
            slot = matches[0]
        else:
            slot = slots.slot_path(root, child_layer, name)
        state = slots.slot_state(slot, expected)
        if state.status != "link-ok":
            findings.append({
                "name": name,
                "status": state.status,
                "detail": f"{slot} → {expected}",
            })
    return {
        "writes": False,
        "repaired": False,
        "doc": str(root),
        "findings": findings,
        "ok": not findings,
        "checked": len(children),
    }


__all__ = ["check", "view"]
