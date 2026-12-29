"""Four-layer knowledge publish points identified by source, date version and commit."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping

from datetime import datetime
from modules.core.foundation.common.filesystem import transaction as tx


class PublishingError(ValueError):
    pass


LAYERS = ("application", "system", "business", "enterprise")
DESIGNS = tuple(f"{layer}/DESIGN.md" for layer in LAYERS)
PREFIX = "docs-publish: version "
CUTOVER = "KB-Cutover: 1"


def version_key(version):
    if not re.fullmatch(r"[0-9]{4}\.[0-9]{4}\.[1-9][0-9]*", version):
        raise PublishingError(f"非法版本: {version}")
    day, serial = version.rsplit(".", 1)
    return datetime.strptime(day, "%Y.%m%d").date(), int(serial)


def check_next(previous, version):
    day, serial = version_key(version)
    prior, number = version_key(previous) if previous else (day, 0)
    if day < prior or serial != (number + 1 if day == prior else 1):
        raise PublishingError("日期倒退或流水不连续")


def _version_field(text):
    # Legacy fixtures use a bare first line. Never search Markdown body examples.
    lines = text.splitlines(keepends=True)
    header = lines[:1]
    if lines and lines[0].strip() == "---":
        end = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
        if end is None:
            raise PublishingError("DESIGN.md 元数据未闭合")
        header = lines[:end]
    fields = list(re.finditer(r"(?m)^version:[ \t]*([^ \t\r\n]*)[ \t]*\r?$", "".join(header)))
    if len(fields) != 1 or not fields[0][1]:
        raise PublishingError("DESIGN.md 缺少唯一版本")
    return fields[0]


def design_version(text):
    return _version_field(text)[1]


def with_design_version(data, version):
    text = data.decode()
    start, end = _version_field(text).span(1)
    return (text[:start] + version + text[end:]).encode()


def point(root, version, commit):
    return dict(source=str(root), version=version, commit=commit, marker=PREFIX + version,
                identity=f"{root}@{version}@{commit}")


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


def history(source):
    root = Path(source).resolve()
    if Path(_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise PublishingError("来源必须是 Git 库根")
    boundary = _git(root, "log", "--first-parent", "--format=%H", "--grep=^KB-Cutover: 1$")
    log = _git(root, "log", "--first-parent", "--reverse", "--format=%H%x09%s",
               "--grep=^docs-publish:")
    old, current = [], []
    for line in log.splitlines():
        commit, subject = line.split("\t", 1)
        if not current and commit != boundary:
            if subject.startswith(PREFIX):
                old.append(point(root, subject[len(PREFIX):], commit))
            continue
        if not subject.startswith(PREFIX):
            raise PublishingError("非法发布标记")
        version = subject[len(PREFIX):]
        check_next(current[-1]["version"] if current else None, version)
        verify_layers(root, commit, version)
        current.append(point(root, version, commit))
    if boundary and not current:
        raise PublishingError("首次切换提交不唯一或发布标记缺失")
    return old, current[::-1]


def verify_layers(root, commit, version, *, legacy=False):
    mapping = {}
    if legacy:
        # 374b2614 renamed the older four-layer layout without rewriting releases.
        roots = set(_git(root, "ls-tree", "--name-only", commit).splitlines())
        if {"company", "solution"} <= roots and not {"enterprise", "business"} & roots:
            mapping = {"enterprise": "company", "business": "solution"}
    for layer in LAYERS:
        name = f"{mapping.get(layer, layer)}/DESIGN.md"
        if design_version(_git(root, "show", f"{commit}:{name}")) != version:
            raise PublishingError(f"{name} 与发布标记不一致")
    return mapping


def list_library_publish_points(source):
    return history(source)[1]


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


def preview_publish_library(root, *, version, source=None):
    repo = Path(root).resolve()
    if repo == Path(__file__).resolve().parents[4]:
        raise PublishingError("拒绝提交当前工作树")
    if Path(source or repo).resolve() != repo or _git(repo, "status", "--porcelain"):
        raise PublishingError("来源不符或工作树不干净")
    old, current = history(repo)
    latest = current[0] if current else old[-1] if old else None
    baseline = tx.snapshot(repo, DESIGNS)
    if any(not state or "target" in state for state in baseline.values()):
        raise PublishingError("缺少四层常规文件")
    versions = {design_version((repo / name).read_text()) for name in DESIGNS}
    if len(versions) != 1 or latest and latest["version"] not in versions:
        raise PublishingError("四层 DESIGN.md 与最近发布标记不一致")
    if latest and not current:
        verify_layers(repo, latest["commit"], latest["version"], legacy=True)
    check_next(current[0]["version"] if current else None, version)
    return dict(point(repo, version, _git(repo, "rev-parse", "HEAD")),
                operation="publish_library", writes=False, root=str(repo), baseline=baseline,
                layers=list(LAYERS), current_version=versions.pop(), cutover=not current)


def publish_library(root, *, version, source, approve):
    plan = preview_publish_library(root, version=version, source=source)
    if library_approval_digest(plan) != approve:
        raise PublishingError("计划已变化或未批准")
    repo = Path(plan["root"])
    changes = {}
    for name in DESIGNS:
        data = with_design_version((repo / name).read_bytes(), version)
        changes[name] = tx.File(data, plan["baseline"][name]["mode"])

    def commit_release():
        if _git(repo, "rev-parse", "HEAD") != plan["commit"]:
            raise PublishingError("来源已变化")
        extra = ["-m", CUTOVER] if plan["cutover"] else []
        _git(repo, "commit", "--only", "-m", plan["marker"], *extra, "--", *DESIGNS)

    tx.commit(repo, changes, plan["baseline"], verify=commit_release)
    selected = select_library_publish_point(repo, version, _git(repo, "rev-parse", "HEAD"))
    return {**plan, **selected, "writes": True}
