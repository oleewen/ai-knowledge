"""Four-layer knowledge publish points identified by source, date version and commit."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping

from . import PublishingError, publish_point

LAYERS = ("application", "system", "business", "enterprise")
MARKER = re.compile(r"^docs-publish: version ([0-9]{4}\.[0-9]{2}\.[0-9]{2})$")
VERSION = re.compile(r"^[0-9]{4}\.[0-9]{2}\.[0-9]{2}$")


def library_approval_digest(plan: Mapping[str, Any]) -> str:
    payload = json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    return hashlib.sha256(payload.encode()).hexdigest()


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
    )
    if result.returncode:
        raise PublishingError(result.stderr.strip() or f"git 失败: {' '.join(args)}")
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
        point = publish_point(version, commit, source=str(root))
        points.append(point)
    return points


def select_library_publish_point(
    source: str | Path, version: str, commit: str | None = None, *, confirm: bool = False,
) -> dict[str, str]:
    points = [item for item in list_library_publish_points(source) if item["version"] == version]
    if commit:
        matched = [item for item in points if item["commit"] == commit]
        if len(matched) != 1:
            raise PublishingError("发布点不能唯一确定，须先确认")
        return matched[0]
    if len(points) == 1:
        return points[0]
    if not points:
        raise PublishingError("没有匹配的发布点")
    if not confirm:
        raise PublishingError("发布点不能唯一确定，须先确认")
    raise PublishingError("确认后仍须给出完整提交")


def _layer_version(path: Path) -> str:
    if not path.is_file():
        raise PublishingError(f"缺少 {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip()
    raise PublishingError(f"缺少 version: {path}")


def preview_publish_library(
    root: str | Path, *, version: str, source: str | None = None,
) -> dict[str, Any]:
    if not VERSION.fullmatch(version):
        raise PublishingError(f"非法发布版本: {version}")
    repo = Path(root)
    versions = [_layer_version(repo / layer / "DESIGN.md") for layer in LAYERS]
    if len(set(versions)) != 1:
        raise PublishingError("四层 DESIGN.md 版本不一致")
    head = ""
    try:
        head = _git(repo, "rev-parse", "HEAD")
    except PublishingError:
        head = ""
    point = publish_point(version, head or "UNCOMMITTED", source=str(Path(source or repo).resolve()))
    return {
        "operation": "publish_library",
        "writes": False,
        "root": str(repo.resolve()),
        "source": point["source"],
        "version": version,
        "commit": point["commit"],
        "marker": point["marker"],
        "identity": point["identity"],
        "current_version": versions[0],
        "layers": list(LAYERS),
    }


def publish_library(
    root: str | Path, *, version: str, source: str, approve: str,
) -> dict[str, Any]:
    plan = preview_publish_library(root, version=version, source=source)
    if library_approval_digest(plan) != approve:
        raise PublishingError("计划已变化或未批准，请重新预览")
    repo = Path(root)
    _refuse_current_worktree(repo)
    for layer in LAYERS:
        path = repo / layer / "DESIGN.md"
        text = path.read_text(encoding="utf-8")
        if re.search(r"(?m)^version:", text):
            text = re.sub(r"(?m)^version:.*$", f"version: {version}", text)
        else:
            text = f"---\nversion: {version}\n---\n" + text
        path.write_text(text, encoding="utf-8")
    commit = _commit_publish_point(repo, version)
    point = publish_point(version, commit, source=str(Path(source or repo).resolve()))
    result = dict(plan)
    result["writes"] = True
    result["commit"] = commit
    result["identity"] = point["identity"]
    result["marker"] = point["marker"]
    return result


def _module_worktree() -> Path:
    module_dir = Path(__file__).resolve().parent
    return Path(_git(module_dir, "rev-parse", "--show-toplevel")).resolve()


def _refuse_current_worktree(repo: Path) -> None:
    if repo.resolve() == _module_worktree():
        raise PublishingError("拒绝提交当前工作树")


def _commit_publish_point(repo: Path, version: str) -> str:
    _refuse_current_worktree(repo)
    marker = f"docs-publish: version {version}"
    for layer in LAYERS:
        _git(repo, "add", "--", f"{layer}/DESIGN.md")
    staged = _git(repo, "diff", "--cached", "--name-only")
    if not staged:
        raise PublishingError("没有可提交的发布变更")
    _git(repo, "commit", "-m", marker)
    if _git(repo, "status", "--porcelain"):
        raise PublishingError("发布提交后工作树仍有未提交变更")
    return _git(repo, "rev-parse", "HEAD")
