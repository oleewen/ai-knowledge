"""Read-only knowledge-library upgrade previews."""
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


def _changed_files(
    source: Path, baseline: str, commit: str, layer: str,
) -> tuple[list[str], list[str]]:
    # 重命名拆成旧路径保留、新路径候选。NUL 分隔避免中文路径被 Git 转义。
    listing = _git(source, "diff", "--name-status", "-z", "--no-renames",
                   baseline, commit, "--", layer)
    fields = iter(listing.split("\0")[:-1])
    changes, removed = [], []
    for status in fields:
        relative = _strip_layer(next(fields), layer)
        if not relative:
            continue
        if status == "D":
            removed.append(relative)
        elif not _protected(relative):
            changes.append(relative)
    return changes, sorted(removed)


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
    if mode == "incremental":
        changes, removed = _changed_files(Path(source), baseline_commit, point["commit"], layer)
    else:
        changes = _tree_files(Path(source), point["commit"], layer)
    plan: dict[str, Any] = {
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
    if mode == "incremental":
        plan["retained_removed"] = removed
    return plan


def apply_library_upgrade(
    library: str | Path,
    *,
    source: str | Path,
    version: str,
    commit: str = "",
    mode: str,
    approve: str,
) -> dict[str, Any]:
    raise UpgradeError("旧知识库升级仅支持预览，请改用 kb-upgrade")


def accept_library_upgrade(library: str | Path, *, approve: str) -> dict[str, Any]:
    raise UpgradeError("旧知识库升级验收已停用，请改用 kb-upgrade")
