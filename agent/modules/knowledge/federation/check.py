"""Read-only federation view and check. Check never repairs slots or manifests."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from modules.knowledge.distribution import lifecycle
from modules.knowledge.federation import relationships, slots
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
    if (root / lifecycle.META).is_file():
        report = relationships.view(root)
        return {"writes": False, "repaired": False, "doc": str(root),
                "entries": [], "relationships": report}
    entries = read_manifest(root / "knowledge-links.yaml", maintenance=True)
    return {"writes": False, "repaired": False, "doc": str(root), "entries": entries}


def _new_check(root: Path, target: str | None) -> dict[str, Any]:
    try:
        report = relationships.view(root)
    except (ValueError, OSError, RuntimeError) as exc:
        message = str(exc)
        status = "legacy" if "旧结构" in message else "invalid"
        return {
            "writes": False, "repaired": False, "doc": str(root),
            "findings": [{"name": "metadata", "status": status,
                          "detail": message}],
            "ok": False, "checked": 0, "relationships": None,
        }
    findings = []
    for problem in report.get("problems") or []:
        findings.append({"name": "metadata", "status": "invalid",
                         "detail": str(problem)})
    parent = report.get("parent")
    parent_status = report.get("parent_status") or {}
    if parent and not parent_status.get("effective"):
        findings.append({
            "name": str(parent.get("id") or "parent"),
            "status": "ineffective",
            "detail": str(parent_status.get("reason") or "父库关系未生效"),
        })
    children = []
    for item in report.get("children_status") or []:
        ref = item.get("ref") or {}
        if target and target not in {
                ref.get("id"), ref.get("repository"), ref.get("directory")}:
            continue
        children.append(item)
        if not item.get("effective"):
            findings.append({
                "name": str(ref.get("id") or "child"),
                "status": "ineffective",
                "detail": str(item.get("reason") or "子库关系未生效"),
            })
    for item in report.get("references_status") or []:
        ref = item.get("ref") or {}
        if target and target not in {
                ref.get("id"), ref.get("repository"), ref.get("directory")}:
            continue
        if not item.get("resolved"):
            findings.append({
                "name": str(ref.get("id") or "reference"),
                "status": "unresolved",
                "detail": str(item.get("reason") or "引用未解析"),
            })
    return {
        "writes": False,
        "repaired": False,
        "doc": str(root),
        "findings": findings,
        "ok": not findings,
        "checked": len(children),
        "relationships": report,
    }


def check(doc: str | Path, target: str | None = None) -> dict[str, Any]:
    """Inspect registered children and slots. Never writes or repairs."""
    root = Path(doc)
    if (root / lifecycle.META).is_file():
        return _new_check(root, target)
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
