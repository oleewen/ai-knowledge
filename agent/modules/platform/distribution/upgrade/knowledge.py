"""Knowledge-library upgrade profile: align a consumer library to a publish point.

Protects library body and federation identity. Baseline updates only after
acceptance. Unknown baseline forbids incremental upgrade. Same version allows
full only.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping

from . import UpgradeError

MARKER = re.compile(r"^docs-publish: version ([0-9]{4}\.[0-9]{2}\.[0-9]{2})$")
PENDING = ".kb-upgrade-pending.json"


def library_approval_digest(plan: Mapping[str, Any]) -> str:
    payload = json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    return hashlib.sha256(payload.encode()).hexdigest()


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
    )
    if result.returncode:
        raise UpgradeError(result.stderr.strip() or f"git 失败: {' '.join(args)}")
    return result.stdout.strip()


def list_library_publish_points(source: str | Path) -> list[dict[str, str]]:
    root = Path(source).resolve()
    log = _git(root, "log", "--format=%H%x09%s")
    points = []
    for line in log.splitlines():
        if "\t" not in line:
            continue
        commit, subject = line.split("\t", 1)
        match = MARKER.fullmatch(subject.strip())
        if not match:
            continue
        version = match.group(1)
        points.append({
            "source": str(root),
            "version": version,
            "commit": commit,
            "marker": f"docs-publish: version {version}",
            "identity": f"{root}@{version}@{commit}",
        })
    return points


def _read_config(library: Path) -> dict[str, str]:
    path = library / ".docsconfig"
    if not path.is_file():
        raise UpgradeError("缺少 .docsconfig")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def _design_version(doc: Path) -> str:
    design = doc / "DESIGN.md"
    if not design.is_file():
        return ""
    for line in design.read_text(encoding="utf-8").splitlines():
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip()
    return ""


def _baseline(library: Path, config: Mapping[str, str]) -> tuple[str, str]:
    version = str(config.get("BASELINE_VERSION") or "").strip() or _design_version(
        library / (config.get("DOC_DIR") or "docs"))
    commit = str(config.get("BASELINE_COMMIT") or "").strip()
    return version, commit


def _select_point(source: Path, version: str, commit: str) -> dict[str, str]:
    points = [item for item in list_library_publish_points(source) if item["version"] == version]
    if commit:
        matched = [item for item in points if item["commit"] == commit]
        if len(matched) != 1:
            raise UpgradeError("发布点不能唯一确定，须先确认提交")
        return matched[0]
    if len(points) != 1:
        raise UpgradeError("发布点不能唯一确定，须先确认提交")
    return points[0]


def _layer_name(config: Mapping[str, str]) -> str:
    layer = config.get("KNOWLEDGE_TYPE") or "application"
    return "enterprise" if layer == "meta" else layer


def _protected(relative: str) -> bool:
    parts = Path(relative).parts
    if not parts:
        return True
    if parts[0] == "knowledge" or parts[0].endswith("-slots"):
        return True
    return relative == "knowledge-links.yaml"


def _strip_layer(path: str, layer: str) -> str | None:
    prefix = layer.rstrip("/") + "/"
    if path == layer:
        return ""
    if path.startswith(prefix):
        return path[len(prefix):]
    return None


def _tree_files(source: Path, commit: str, layer: str) -> list[str]:
    listing = _git(source, "ls-tree", "-r", "--name-only", commit, "--", layer)
    files = []
    for line in listing.splitlines():
        relative = _strip_layer(line, layer)
        if relative and not _protected(relative):
            files.append(relative)
    return files


def _changed_files(source: Path, baseline: str, commit: str, layer: str) -> list[str]:
    listing = _git(source, "diff", "--name-only", baseline, commit, "--", layer)
    files = []
    for line in listing.splitlines():
        relative = _strip_layer(line, layer)
        if relative and not _protected(relative):
            files.append(relative)
    return files


def _planned_changes(
    source: Path, *, commit: str, layer: str, mode: str, baseline_commit: str,
) -> list[str]:
    if mode == "incremental":
        return _changed_files(source, baseline_commit, commit, layer)
    return _tree_files(source, commit, layer)


def preview_library_upgrade(
    library: str | Path,
    *,
    source: str | Path,
    version: str,
    commit: str = "",
    mode: str,
) -> dict[str, Any]:
    if mode not in {"full", "incremental"}:
        raise UpgradeError(f"非法升级模式: {mode}")
    root = Path(library)
    config = _read_config(root)
    baseline_version, baseline_commit = _baseline(root, config)
    point = _select_point(Path(source), version, commit)
    if mode == "incremental":
        if not baseline_version or not baseline_commit:
            raise UpgradeError("基线不明，禁止增量升级")
        known = [
            item for item in list_library_publish_points(source)
            if item["version"] == baseline_version and item["commit"] == baseline_commit
        ]
        if not known:
            raise UpgradeError("基线不明，禁止增量升级")
        if baseline_version == version:
            raise UpgradeError("同版本仅允许全量升级")
    elif baseline_version and baseline_version == version and mode != "full":
        raise UpgradeError("同版本仅允许全量升级")
    if baseline_version and baseline_version == version and mode == "incremental":
        raise UpgradeError("同版本仅允许全量升级")
    layer = _layer_name(config)
    changes = _planned_changes(
        Path(source), commit=point["commit"], layer=layer, mode=mode,
        baseline_commit=baseline_commit)
    return {
        "operation": "upgrade_library",
        "writes": False,
        "library": str(root.resolve()),
        "source": point["source"],
        "version": point["version"],
        "commit": point["commit"],
        "mode": mode,
        "baseline_version": baseline_version,
        "baseline_commit": baseline_commit,
        "changes": changes,
        "protect": ["knowledge-body", "federation"],
        "baseline_updated": False,
    }


def _show_bytes(source: Path, commit: str, relative: str) -> bytes | None:
    result = subprocess.run(
        ["git", "-C", str(source), "show", f"{commit}:{relative}"],
        capture_output=True,
    )
    if result.returncode:
        return None
    return result.stdout


def apply_library_upgrade(
    library: str | Path,
    *,
    source: str | Path,
    version: str,
    commit: str = "",
    mode: str,
    approve: str,
) -> dict[str, Any]:
    plan = preview_library_upgrade(
        library, source=source, version=version, commit=commit, mode=mode)
    if library_approval_digest(plan) != approve:
        raise UpgradeError("计划已变化或未批准，请重新预览")
    root = Path(library)
    config = _read_config(root)
    doc = root / (config.get("DOC_DIR") or "docs")
    layer = _layer_name(config)
    body = doc / "knowledge"
    body_snapshot = {}
    if body.is_dir():
        for path in body.rglob("*"):
            if path.is_file() and not path.is_symlink():
                body_snapshot[path.relative_to(body).as_posix()] = path.read_bytes()
    links = doc / "knowledge-links.yaml"
    links_text = links.read_text(encoding="utf-8") if links.is_file() else None
    source_root = Path(source)
    for relative in plan["changes"]:
        raw = _show_bytes(source_root, plan["commit"], f"{layer}/{relative}")
        dest = doc / relative
        if raw is None:
            if dest.exists() or dest.is_symlink():
                dest.unlink()
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    if body.is_dir() or body_snapshot:
        body.mkdir(parents=True, exist_ok=True)
        for relative, raw in body_snapshot.items():
            path = body / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    if links_text is not None:
        links.write_text(links_text, encoding="utf-8")
    pending = {
        "version": plan["version"],
        "commit": plan["commit"],
        "source": plan["source"],
        "mode": mode,
    }
    (root / PENDING).write_text(json.dumps(pending, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result = dict(plan)
    result["writes"] = True
    result["baseline_updated"] = False
    result["accept_digest"] = library_approval_digest(pending)
    return result


def accept_library_upgrade(library: str | Path, *, approve: str) -> dict[str, Any]:
    root = Path(library)
    pending_path = root / PENDING
    if not pending_path.is_file():
        raise UpgradeError("没有待验收的升级")
    pending = json.loads(pending_path.read_text(encoding="utf-8"))
    if library_approval_digest(pending) != approve:
        raise UpgradeError("验收摘要不匹配")
    config_path = root / ".docsconfig"
    lines = []
    seen_version = seen_commit = False
    for line in config_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("BASELINE_VERSION="):
            lines.append(f"BASELINE_VERSION={pending['version']}")
            seen_version = True
        elif line.startswith("BASELINE_COMMIT="):
            lines.append(f"BASELINE_COMMIT={pending['commit']}")
            seen_commit = True
        else:
            lines.append(line)
    if not seen_version:
        lines.append(f"BASELINE_VERSION={pending['version']}")
    if not seen_commit:
        lines.append(f"BASELINE_COMMIT={pending['commit']}")
    config_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    config = _read_config(root)
    design = root / (config.get("DOC_DIR") or "docs") / "DESIGN.md"
    if design.is_file():
        text = design.read_text(encoding="utf-8")
        if re.search(r"(?m)^version:", text):
            text = re.sub(r"(?m)^version:.*$", f"version: {pending['version']}", text)
        else:
            text = f"---\nversion: {pending['version']}\n---\n" + text
        design.write_text(text, encoding="utf-8")
    pending_path.unlink()
    return {"baseline_updated": True, "version": pending["version"], "commit": pending["commit"]}
