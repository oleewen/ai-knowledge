#!/usr/bin/env python3
"""Validate, resolve and archive SDD feature sessions without overwriting conflicts."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

FEATURE_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
STATUS_LINE = re.compile(r"^(?P<prefix>\*\*Status:\*\*|Status:)[ \t]*(?P<value>[A-Za-z0-9_-]+)[ \t]*$")
CHECKBOX_LINE = re.compile(r"^[ \t]*[-*][ \t]+\[(?P<mark>[ xX])\][ \t]+(?P<text>.*\S)[ \t]*$")
VALID_STATUSES = {"ready-for-agent", "claimed", "resolved"}
FENCE_START = re.compile(r"^[ \t]*(`{3,}|~{3,})")


class CloseoutError(Exception):
    """A user-facing validation or filesystem error."""


@dataclass(frozen=True)
class Acceptance:
    line_number: int
    checked: bool
    text: str


@dataclass(frozen=True)
class Issue:
    path: Path
    status: str
    status_line: int
    status_prefix: str
    checks: tuple[Acceptance, ...]
    comments: str = ""

    @property
    def unchecked(self) -> tuple[Acceptance, ...]:
        return tuple(item for item in self.checks if not item.checked)

    @property
    def has_implementation_evidence(self) -> bool:
        return re.search(r"(实现：|实现:|implemented|patch|diff|源文件|代码路径)", self.comments, re.I) is not None

    @property
    def has_verification_evidence(self) -> bool:
        return re.search(r"(验证：|验证:|unittest|pytest|exit-code|退出码|测试结果|测试通过|验证通过)", self.comments, re.I) is not None


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _comments_text(lines: list[tuple[int, str]]) -> str:
    """Return the text after the Comments heading, excluding fenced code."""
    out: list[str] = []
    in_comments = False
    for _, line in lines:
        if line.startswith("## "):
            in_comments = line.strip() == "## Comments"
            continue
        if in_comments:
            out.append(line)
    return "\n".join(out).strip()


def _unfenced_lines(text: str) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
            continue
        match = FENCE_START.match(line)
        if match:
            marker = match.group(1)
            fence = marker[0] * len(marker)
            continue
        lines.append((number, line))
    return lines


def _read_issue(path: Path) -> Issue:
    text = path.read_text(encoding="utf-8")
    status_matches: list[tuple[int, str, str]] = []
    checks: list[Acceptance] = []
    lines = _unfenced_lines(text)
    comments = _comments_text(lines)
    has_acceptance_heading = any(line.strip() == "## 验收条件" for _, line in lines)
    in_acceptance = not has_acceptance_heading
    for number, line in lines:
        if line.startswith("## "):
            in_acceptance = line.strip() == "## 验收条件"
            continue
        status = STATUS_LINE.match(line)
        if status:
            status_matches.append((number, status.group("prefix"), status.group("value")))
        checkbox = CHECKBOX_LINE.match(line)
        if checkbox and in_acceptance:
            checks.append(
                Acceptance(
                    line_number=number,
                    checked=checkbox.group("mark").lower() == "x",
                    text=checkbox.group("text"),
                )
            )
    if len(status_matches) != 1:
        raise CloseoutError(f"{path}: 必须且只能有一条 Status，实际 {len(status_matches)} 条")
    line_number, prefix, status = status_matches[0]
    if status not in VALID_STATUSES:
        raise CloseoutError(f"{path}:{line_number}: 非法 Status {status!r}，允许 {sorted(VALID_STATUSES)}")
    if not checks:
        raise CloseoutError(f"{path}: 缺少验收条件复选框（- [ ] 或 - [x]）")
    return Issue(path=path, status=status, status_line=line_number, status_prefix=prefix, checks=tuple(checks), comments=comments)


def _validate_tree(feature_dir: Path, sdd_root: Path) -> None:
    if feature_dir.is_symlink():
        raise CloseoutError(f"{feature_dir}: 功能目录不能是软链")
    resolved_root = sdd_root.resolve()
    try:
        feature_dir.resolve(strict=True).relative_to(resolved_root)
    except (OSError, ValueError) as exc:
        raise CloseoutError(f"{feature_dir}: 路径越出 {sdd_root}") from exc
    for dirpath, dirnames, filenames in os.walk(feature_dir, followlinks=False):
        parent = Path(dirpath)
        for name in dirnames + filenames:
            path = parent / name
            if path.is_symlink():
                raise CloseoutError(f"{path}: 功能目录内禁止软链，避免归档越界或丢失目标内容")
            try:
                path.resolve(strict=True).relative_to(resolved_root)
            except (OSError, ValueError) as exc:
                raise CloseoutError(f"{path}: 路径越出 {sdd_root}") from exc


def _issue_files(feature_dir: Path) -> list[Path]:
    issues_dir = feature_dir / "issues"
    if issues_dir.is_symlink() or not issues_dir.is_dir():
        raise CloseoutError(f"{issues_dir}: 缺少 issues 目录")
    files = sorted(path for path in issues_dir.glob("*.md") if path.is_file() and not path.is_symlink())
    if not files:
        raise CloseoutError(f"{issues_dir}: 未找到 issue 文件")
    invalid = [path.name for path in files if not re.match(r"^[0-9]{2}-[^/]+\.md$", path.name)]
    if invalid:
        raise CloseoutError(f"{issues_dir}: issue 文件名必须为 NN-slug.md，非法: {', '.join(invalid)}")
    return files


def _normalize_feature(feature: str) -> str:
    feature = feature.removeprefix("feature-")
    if not FEATURE_NAME.fullmatch(feature):
        raise CloseoutError(f"非法 feature 名称 {feature!r}，只允许 kebab-case")
    return feature


def _feature_dir(root: Path, feature: str, *, archived: bool) -> Path:
    feature = _normalize_feature(feature)
    sdd_root = root / ".sdd"
    parent = sdd_root / "archive" if archived else sdd_root
    return parent / f"feature-{feature}"


def _load_feature(root: Path, feature: str, *, archived: bool) -> tuple[Path, list[Issue]]:
    sdd_root = root / ".sdd"
    feature_dir = _feature_dir(root, feature, archived=archived)
    if not feature_dir.exists():
        raise CloseoutError(f"{feature_dir}: 目录不存在")
    _validate_tree(feature_dir, sdd_root)
    spec = feature_dir / "spec.md"
    if spec.is_symlink() or not spec.is_file():
        raise CloseoutError(f"{feature_dir}: 缺少普通 spec.md")
    issues = [_read_issue(path) for path in _issue_files(feature_dir)]
    return feature_dir, issues


def _format_issue_failures(issue: Issue) -> list[str]:
    errors: list[str] = []
    if issue.status == "resolved" and issue.unchecked:
        details = ", ".join(f"第 {item.line_number} 行" for item in issue.unchecked)
        errors.append(f"{issue.path}: resolved 但仍有 {len(issue.unchecked)} 条验收条件未勾销（{details}）")
    return errors


def _issue_progress(issue: Issue) -> tuple[int, int]:
    return sum(1 for item in issue.checks if item.checked), len(issue.checks)


def _progress_line(name: str, issues: list[Issue]) -> str:
    statuses = {status: sum(1 for issue in issues if issue.status == status) for status in sorted(VALID_STATUSES)}
    checked = sum(_issue_progress(issue)[0] for issue in issues)
    total = sum(_issue_progress(issue)[1] for issue in issues)
    pending = [issue.path.stem for issue in issues if issue.status != "resolved"]
    return (
        f"进度：feature-{name}: {len(issues)} 个 issue，{checked}/{total} 条验收条件已勾销；"
        f"ready-for-agent={statuses.get('ready-for-agent', 0)}, claimed={statuses.get('claimed', 0)}, "
        f"resolved={statuses.get('resolved', 0)}；未完成={len(pending)}"
    )


def _format_evidence_failures(issue: Issue) -> list[str]:
    errors: list[str] = []
    if issue.status == "claimed" and not issue.has_implementation_evidence:
        errors.append(f"{issue.path}: claimed 但 Comments 缺少实现证据（路径/代码/diff）")
    if issue.status == "claimed" and not issue.has_verification_evidence:
        errors.append(f"{issue.path}: claimed 但 Comments 缺少验证证据（测试/命令/退出码/通过失败）")
    return errors


def _tool_version() -> str:
    """A small identity for the installed skill copy; source changes invalidate it."""
    return _sha256(Path(__file__).read_bytes())[:12]


def _check_feature(
    root: Path,
    feature: str,
    *,
    archived: bool,
    issues: list[Issue],
    require_complete: bool = False,
    require_evidence: bool = False,
) -> list[str]:
    errors: list[str] = []
    for issue in issues:
        errors.extend(_format_issue_failures(issue))
        if require_evidence:
            errors.extend(_format_evidence_failures(issue))
    if archived:
        for issue in issues:
            if issue.status != "resolved":
                errors.append(f"{issue.path}: 已归档 issue 状态必须为 resolved，实际 {issue.status}")
            if issue.unchecked:
                errors.append(f"{issue.path}: 已归档 issue 仍有未勾销验收条件")
    if require_complete and any(issue.status != "resolved" for issue in issues):
        unresolved = [issue.path.stem for issue in issues if issue.status != "resolved"]
        errors.append(
            f"{feature}: 未完成 issue {', '.join(unresolved)}；"
            "全部验收条件核实并 resolve 后才能宣称完成"
        )
    qualified = ("archive/feature-" if archived else "feature-") + feature
    for error in errors:
        print(f"[FAIL] {qualified}: {error}", file=sys.stderr)
    if not errors:
        checked = sum(len(issue.checks) for issue in issues)
        print(f"[OK] {qualified}: {len(issues)} 个 issue，{checked} 条验收条件状态合法")
    return errors


def check_all(
    root: Path,
    feature: str | None = None,
    *,
    show_summary: bool = False,
    require_complete: bool = False,
    require_evidence: bool = False,
) -> int:
    if feature is not None:
        feature = _normalize_feature(feature)
    sdd_root = root / ".sdd"
    if not sdd_root.exists():
        print(f"[OK] 无 SDD 会话目录：{sdd_root}")
        return 0
    if sdd_root.is_symlink() or not sdd_root.is_dir():
        print(f"[FAIL] {sdd_root}: SDD 根目录必须是普通目录", file=sys.stderr)
        return 1
    candidates: list[tuple[str, bool]] = []
    if feature is not None:
        active = _feature_dir(root, feature, archived=False)
        archived = _feature_dir(root, feature, archived=True)
        if active.exists() and archived.exists():
            print(f"[FAIL] feature-{feature}: 活跃与归档目录同时存在", file=sys.stderr)
            return 1
        if active.exists():
            candidates.append((feature, False))
        elif archived.exists():
            candidates.append((feature, True))
        else:
            print(f"[FAIL] feature-{feature}: 活跃与归档目录均不存在", file=sys.stderr)
            return 1
    else:
        for path in sorted(sdd_root.glob("feature-*")):
            if path.is_dir() and path.name.startswith("feature-"):
                candidates.append((path.name.removeprefix("feature-"), False))
        archive_root = sdd_root / "archive"
        if archive_root.is_dir():
            for path in sorted(archive_root.glob("feature-*")):
                if path.is_dir() and path.name.startswith("feature-"):
                    candidates.append((path.name.removeprefix("feature-"), True))
    errors: list[str] = []
    active_names = {name for name, archived in candidates if not archived}
    archived_names = {name for name, archived in candidates if archived}
    for name in sorted(active_names & archived_names):
        message = f"feature-{name}: 活跃与归档目录同时存在，必须先核实并消除重复"
        print(f"[FAIL] {message}", file=sys.stderr)
        errors.append(message)
    for name, archived in candidates:
        try:
            _, issues = _load_feature(root, name, archived=archived)
        except CloseoutError as exc:
            message = str(exc)
            print(f"[FAIL] {message}", file=sys.stderr)
            errors.append(message)
            continue
        if show_summary:
            print(_progress_line(name, issues))
        feature_errors = _check_feature(
            root,
            name,
            archived=archived,
            issues=issues,
            require_complete=require_complete,
            require_evidence=require_evidence,
        )
        errors.extend(feature_errors)
        # A completed or superseded feature must be moved out of the active
        # area. This is a hard invariant for explicit and bulk checks alike.
        if not archived and not feature_errors and all(issue.status == "resolved" for issue in issues):
            message = f"feature-{name}: 所有 issue 已 resolved，但目录仍在活跃区；请执行 sdd-closeout.py archive {name}"
            print(f"[FAIL] {message}", file=sys.stderr)
            errors.append(message)
    if errors:
        return 1
    print(f"[OK] SDD 收尾不变量检查通过（{len(candidates)} 个 feature；tool {_tool_version()}）")
    return 0

def _atomic_write(path: Path, data: bytes, mode: int) -> None:
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    temp_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_path, mode)
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def resolve_issue(root: Path, feature: str, selector: str) -> int:
    feature = _normalize_feature(feature)
    _, issues = _load_feature(root, feature, archived=False)
    matches: list[Issue] = []
    normalized = f"{int(selector):02d}" if selector.isdigit() else selector
    for issue in issues:
        name = issue.path.name
        if issue.path.stem == normalized or name == selector or name.startswith(f"{normalized}-"):
            matches.append(issue)
    if len(matches) != 1:
        print(f"[FAIL] {selector}: 在 feature-{feature} 中必须唯一匹配一个 issue，实际 {len(matches)} 个", file=sys.stderr)
        return 1
    issue = matches[0]
    mismatches = _format_issue_failures(issue) if issue.status == "resolved" else [
        f"{issue.path}: 仍有 {len(issue.unchecked)} 条验收条件未勾销：\n" + "\n".join(
            f"  - 第 {item.line_number} 行: {item.text}" for item in issue.unchecked
        )
    ] if issue.unchecked else []
    if issue.status == "claimed":
        mismatches.extend(_format_evidence_failures(issue))
    if mismatches:
        print(f"[FAIL] 拒绝将 {issue.path} 标记为 resolved", file=sys.stderr)
        for message in mismatches:
            print(f"[FAIL] {message}", file=sys.stderr)
        return 1
    if issue.status == "resolved":
        print(f"[OK] {issue.path}: 已是 resolved 且验收条件全部勾销")
        return 0
    before = issue.path.read_bytes()
    original_stat = issue.path.stat()
    lines = before.decode("utf-8").splitlines(keepends=True)
    line = lines[issue.status_line - 1]
    ending = line[len(line.rstrip("\r\n")):]
    lines[issue.status_line - 1] = f"{issue.status_prefix} resolved{ending}"
    updated = "".join(lines).encode("utf-8")
    if issue.path.stat().st_mtime_ns != original_stat.st_mtime_ns or _sha256(issue.path.read_bytes()) != _sha256(before):
        raise CloseoutError(f"{issue.path}: 写入前检测到外部改动，停止覆盖")
    _atomic_write(issue.path, updated, original_stat.st_mode & 0o777)
    reread = _read_issue(issue.path)
    if reread.status != "resolved" or reread.unchecked:
        raise CloseoutError(f"{issue.path}: 写后复核失败，文件状态与预期不一致")
    print(f"[OK] {issue.path}: {len(reread.checks)} 条验收条件已全部勾销，Status 已设为 resolved")
    return 0


def _snapshot(path: Path) -> dict[str, tuple[str, str]]:
    snapshot: dict[str, tuple[str, str]] = {}
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        parent = Path(dirpath)
        for name in sorted(dirnames + filenames):
            item = parent / name
            if item.is_symlink():
                raise CloseoutError(f"{item}: 禁止软链")
            rel = item.relative_to(path).as_posix()
            if item.is_dir():
                snapshot[rel] = ("dir", "")
            elif item.is_file():
                snapshot[rel] = ("file", _sha256(item.read_bytes()))
    return snapshot


def _feature_title(feature_dir: Path, feature: str) -> str:
    spec = feature_dir / "spec.md"
    if spec.is_file() and not spec.is_symlink():
        try:
            text = spec.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""
        for line in text.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                if title:
                    return title
    return f"feature-{feature}"


def _archived_row(feature: str, title: str, summary: str) -> str:
    safe_title = title.replace("|", "\\|")
    safe_summary = summary.replace("|", "\\|")
    return (
        f"| {safe_title} | [spec.md](archive/feature-{feature}/spec.md) · "
        f"[issues](archive/feature-{feature}/issues/) | {safe_summary} |"
    )


def _update_index(text: str, feature: str, title: str, summary: str) -> str:
    lines = text.splitlines()
    pending = re.compile(r"\]\((?:\./)?feature-" + re.escape(feature) + r"/")
    archived_link = f"(archive/feature-{feature}/"
    output: list[str] = []
    section = ""
    in_pending = False
    for line in lines:
        if line.startswith("## "):
            section = line[3:].strip()
            in_pending = section == "待实施"
            output.append(line)
            continue
        if in_pending and pending.search(line):
            continue
        if in_pending and line == "" and output and output[-1] == "":
            continue
        output.append(line)
    if not any(line.startswith("## 已归档") for line in output):
        while output and output[-1] == "":
            output.pop()
        output.extend(["", "## 已归档", "", "| 功能 | 归档入口 | 说明 |", "| --- | --- | --- |"])
    if not any(archived_link in line for line in output):
        start = next(index for index, line in enumerate(output) if line.startswith("## 已归档"))
        end = next((index for index in range(start + 1, len(output)) if output[index].startswith("## ")), len(output))
        insert_at = start + 1
        for index in range(start + 1, end):
            if output[index].startswith("|"):
                insert_at = index + 1
        if insert_at == start + 1:
            output[start + 1:start + 1] = ["", "| 功能 | 归档入口 | 说明 |", "| --- | --- | --- |"]
            insert_at += 4
            end += 4
        output.insert(insert_at, _archived_row(feature, title, summary))
    while output and output[-1] == "":
        output.pop()
    return "\n".join(output) + "\n"


def _prepare_index(root: Path, feature: str, title: str, summary: str) -> tuple[Path, bytes | None]:
    index = root / ".sdd" / "README.md"
    if index.is_symlink():
        raise CloseoutError(f"{index}: README.md 不能是软链")
    if index.is_file():
        original = index.read_bytes()
        try:
            text = original.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CloseoutError(f"{index}: 不是 UTF-8 文本，拒绝改写") from exc
        updated_text = _update_index(text, feature, title, summary)
        updated = updated_text.encode("utf-8")
        return index, None if updated == original else updated
    base = "# SDD 功能索引\n\n## 待实施\n\n## 已归档\n\n| 功能 | 归档入口 | 说明 |\n| --- | --- | --- |\n"
    updated_text = _update_index(base, feature, title, summary)
    return index, updated_text.encode("utf-8")


def archive_feature(root: Path, feature: str, summary: str | None = None) -> int:
    feature = _normalize_feature(feature)
    sdd_root = root / ".sdd"
    if not sdd_root.is_dir() or sdd_root.is_symlink():
        print(f"[FAIL] {sdd_root}: 缺少普通 SDD 根目录", file=sys.stderr)
        return 1
    active = _feature_dir(root, feature, archived=False)
    target = _feature_dir(root, feature, archived=True)
    if target.is_symlink():
        print(f"[FAIL] {target}: 归档目录不能是软链", file=sys.stderr)
        return 1
    if not active.exists():
        if target.exists():
            if target.is_symlink():
                print(f"[FAIL] {target}: 归档目录不能是软链", file=sys.stderr)
                return 1
            _, issues = _load_feature(root, feature, archived=True)
            errors = _check_feature(root, feature, archived=True, issues=issues)
            if errors:
                return 1
            index = root / ".sdd" / "README.md"
            if index.is_symlink():
                print(f"[FAIL] {index}: README.md 不能是软链", file=sys.stderr)
                return 1
            # If the index already references the archive, do not overwrite it
            # with a caller-supplied summary during an idempotent retry.
            if index.is_file() and f"(archive/feature-{feature}/spec.md)" in index.read_text(encoding="utf-8"):
                print(f"[OK] feature-{feature}: 已在归档目录中且索引已登记")
                return 0
            title = _feature_title(target, feature)
            index, content = _prepare_index(root, feature, title, summary or f"已归档（feature-{feature}）")
            if content is not None:
                try:
                    _atomic_write(index, content, index.stat().st_mode & 0o777 if index.exists() else 0o644)
                except OSError as exc:
                    print(f"[FAIL] {index}: 索引更新失败，归档目录保留但索引未同步: {exc}", file=sys.stderr)
                    return 1
            print(f"[OK] feature-{feature}: 已在归档目录中")
            return 0
        print(f"[FAIL] feature-{feature}: 活跃与归档目录均不存在", file=sys.stderr)
        return 1
    _, issues = _load_feature(root, feature, archived=False)
    errors: list[str] = []
    for issue in issues:
        errors.extend(_format_issue_failures(issue))
        if issue.status != "resolved":
            errors.append(f"{issue.path}: 仍为 {issue.status}，所有 issue resolved 后才可归档")
    if errors:
        for error in errors:
            print(f"[FAIL] {error}", file=sys.stderr)
        print(f"[FAIL] feature-{feature}: 归档条件未满足，目录保持原状", file=sys.stderr)
        return 1
    title = _feature_title(active, feature)
    row_summary = summary or f"已完成并归档（feature-{feature}）"
    index, content = _prepare_index(root, feature, title, row_summary)
    moved = False
    if target.exists():
        if target.is_symlink():
            print(f"[FAIL] {target}: 归档目录不能是软链", file=sys.stderr)
            return 1
        if _snapshot(active) != _snapshot(target):
            print(f"[FAIL] {target}: 已存在不同内容，拒绝覆盖", file=sys.stderr)
            return 1
        shutil.rmtree(active)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        active.rename(target)
        moved = True
    try:
        if content is not None:
            mode = index.stat().st_mode & 0o777 if index.exists() else 0o644
            _atomic_write(index, content, mode)
    except Exception as exc:
        if moved and target.exists() and not active.exists():
            target.rename(active)
        rollback_note = "已回滚目录移动" if moved else "活跃目录与归档目录内容相同，保留归档副本并停止本次操作"
        print(f"[FAIL] feature-{feature}: 索引更新失败，{rollback_note}: {exc}", file=sys.stderr)
        return 1
    if not target.is_dir() or active.exists():
        print(f"[FAIL] feature-{feature}: 归档后目录状态不符合预期", file=sys.stderr)
        return 1
    _, archived_issues = _load_feature(root, feature, archived=True)
    _check_feature(root, feature, archived=True, issues=archived_issues)
    print(f"[OK] feature-{feature}: 已归档并更新 SDD 功能索引")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="只读校验 SDD 状态与验收条件")
    check.add_argument("--root", type=Path, default=None)
    check.add_argument("--feature", default=None)
    check.add_argument("--summary", action="store_true", help="输出每个 feature 的 issue 与验收进度")
    check.add_argument("--require-complete", action="store_true", help="要求所有 issue 已 resolved")
    check.add_argument("--require-evidence", action="store_true", help="要求 claimed issue 有实现与验证证据")
    resolve = commands.add_parser("resolve", help="验收条件全部勾销后标记 issue 为 resolved")
    resolve.add_argument("--root", type=Path, default=None)
    resolve.add_argument("feature")
    resolve.add_argument("issue", help="任务编号（如 01）、文件名或 slug")
    archive = commands.add_parser("archive", help="全部 issue resolved 后整目录归档并更新索引")
    archive.add_argument("--root", type=Path, default=None)
    archive.add_argument("feature")
    archive.add_argument("--summary", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = (args.root or Path.cwd()).resolve()
    try:
        if args.command == "check":
            return check_all(
                root,
                args.feature,
                show_summary=args.summary,
                require_complete=args.require_complete,
                require_evidence=args.require_evidence,
            )
        if args.command == "resolve":
            return resolve_issue(root, args.feature, args.issue)
        return archive_feature(root, args.feature, args.summary)
    except CloseoutError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
