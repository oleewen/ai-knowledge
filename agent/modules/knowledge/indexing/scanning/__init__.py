"""Read-only candidate scanning plus explicit completion-anchor reads/writes.

Domain logic extracted from docs-indexing: the scan enumerates candidates
without reading business content; completion anchors update only
`sdx-indexing:indexing_finished_ms` outside code and metadata, never moving
the scan baseline on a partial run. Anchor writes go through a single
same-directory temp file then atomic replace, preserving other bytes.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RE_HTML_MS = re.compile(rb"<!--\s*sdx-indexing:indexing_finished_ms=([^\r\n]*?)\s*-->")
ANCHOR_FMT = "<!-- sdx-indexing:indexing_finished_ms={ms} -->"
RE_RUNTIME_MARKER = re.compile(rb"<!--\s*docs-indexing:(begin|end)\s*-->")
RE_PROTECTED_MARKER = re.compile(rb"<!--\s*(docs-build(?::[\w-]+)*):(begin|end)\s*-->")

EXCLUDED_DIRS = {"node_modules", "target", "build"}
EXCLUDED_FILES = {".DS_Store"}
EXCLUDED_SUFFIXES = {".log", ".class", ".jar"}
DEPTH_ONE = {".md", ".yml", ".yaml", ".json", ".sh"}
DEPTH_TWO = DEPTH_ONE | {".py", ".js", ".ts", ".tsx", ".java"}


def _load_body_regions():
    """Import Foundation ``body_regions`` through the public package."""
    from modules.core.foundation.common.markdown import body_regions

    return body_regions


_BODY_REGIONS = None


def body_regions(content: bytes) -> tuple[list[tuple[int, int]], bool]:
    """Locate body bytes outside metadata and code; report safe EOF appends."""
    global _BODY_REGIONS
    if _BODY_REGIONS is None:
        _BODY_REGIONS = _load_body_regions()
    return _BODY_REGIONS(content)


def unfenced_matches(content: bytes, pattern: re.Pattern[bytes]):
    """Find body markers, preserving metadata and code examples."""
    regions, _ = body_regions(content)
    for start, end in regions:
        yield from pattern.finditer(content, start, end)


def positive_ms(value) -> int:
    """Accept decimal positive integers, without signs or fractions."""
    text = str(value)
    if not re.fullmatch(r"[0-9]+", text) or int(text) <= 0:
        raise ValueError("时间须为正整数 epoch ms")
    return int(text)


def display_time(milliseconds: int) -> str:
    """Keep human-facing timestamps explicit about timezone and epoch units."""
    instant = datetime.fromtimestamp(milliseconds // 1000, timezone(timedelta(hours=8)))
    return f"{instant:%Y-%m-%d %H:%M:%S} +08（{milliseconds}）"


def read_guide(path: Path) -> bytes:
    content = Path(path).read_bytes()
    content.decode("utf-8")
    return content


def read_baseline_ms(path) -> int:
    """Return the first real anchor; absent guides or anchors return zero."""
    try:
        content = read_guide(Path(path))
    except FileNotFoundError:
        return 0
    first = next(unfenced_matches(content, RE_HTML_MS), None)
    return positive_ms(first.group(1).decode("ascii")) if first else 0


def atomic_write(path: Path, content: bytes) -> None:
    """Replace a regular file atomically, preserving existing permission bits."""
    import stat as _stat
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"拒绝写入输出软链: {path}")
    current = path.stat() if path.exists() else None
    if current and not _stat.S_ISREG(current.st_mode):
        raise ValueError(f"输出不是普通文件: {path}")
    mode = _stat.S_IMODE(current.st_mode) if current else 0o644
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def append_block(original: bytes, block: bytes) -> bytes:
    """Append without stripping or normalizing any existing bytes."""
    _, safe_append = body_regions(original)
    if not safe_append:
        raise ValueError("指南存在未闭合的 frontmatter 或代码围栏，无法安全追加")
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    separator = b"" if not original or original.endswith(newline * 2) else newline
    if original and not original.endswith(newline):
        separator += newline
    return original + separator + block + newline


def write_anchor(path, finished_ms: int) -> None:
    """Normalize real anchors to one occurrence while preserving all other bytes."""
    if finished_ms <= 0:
        raise ValueError("finished_ms 须为正整数")
    guide = Path(path)
    if guide.is_symlink():
        raise ValueError(f"拒绝写入输出软链: {guide}")
    original = read_guide(guide)
    if not original.strip():
        raise ValueError(f"指南为空，完成指南后才能写入锚点: {guide}")
    marker = ANCHOR_FMT.format(ms=finished_ms).encode("ascii")
    matches = list(unfenced_matches(original, RE_HTML_MS))
    if matches:
        pieces = []
        offset = 0
        for index, match in enumerate(matches):
            pieces.extend((original[offset:match.start()], marker if index == 0 else b""))
            offset = match.end()
        pieces.append(original[offset:])
        updated = b"".join(pieces)
    else:
        updated = append_block(original, marker)
    atomic_write(guide, updated)


def repository_path(repo: Path, path: Path) -> Path:
    candidate = Path(path) if Path(path).is_absolute() else Path(repo) / path
    if not candidate.resolve().is_relative_to(Path(repo)):
        raise ValueError(f"路径须位于仓库内: {path}")
    return candidate.parent.resolve() / candidate.name


def collect_candidates(root: Path, depth: int) -> list[Path]:
    """Walk regular files only; scandir errors propagate to the exit code."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"扫描根不存在、不是目录或为软链: {root}")
    candidates = []
    pending = [root]
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                if entry.is_symlink() or entry.name.startswith("."):
                    continue
                path = Path(entry.path)
                if entry.is_dir(follow_symlinks=False):
                    if entry.name not in EXCLUDED_DIRS:
                        pending.append(path)
                elif entry.is_file(follow_symlinks=False):
                    if entry.name in EXCLUDED_FILES or path.suffix in EXCLUDED_SUFFIXES:
                        continue
                    extensions = DEPTH_ONE if depth == 1 else DEPTH_TWO
                    if depth == 3 or path.suffix in extensions:
                        candidates.append(path.relative_to(root))
    return sorted(candidates)


def markdown_code(value: str) -> str:
    """Keep unusual path characters from breaking generated Markdown tables."""
    value = value.replace("\r", "\\r").replace("\n", "\\n").replace("|", "&#124;")
    fence = "`" * (max((len(run) for run in re.findall(r"`+", value)), default=0) + 1)
    return f"{fence} {value} {fence}" if "`" in value else f"{fence}{value}{fence}"


def runtime_report(args, repo: Path, output: Path, candidates: list[Path], baseline: int) -> str:
    scanned_ms = time.time_ns() // 1_000_000
    directories = sorted({str(path.parent) for path in candidates})
    rows = [
        f"### 扫描运行（{display_time(scanned_ms)}）",
        "", "| 项 | 值 |", "|----|----|",
        f"| mode / depth | `{args.mode} / {args.depth}` |",
        f"| 文件总数 | `{len(candidates)}` |",
        f"| 输出路径 | {markdown_code('./' + str(Path(output).relative_to(repo)))} |",
        "| 扫描含义 | 候选文件统计；未读取业务内容，未生成指南 |",
    ]
    if args.mode == "incremental":
        rows.extend((
            f"| 增量基线 | `{baseline}`；{display_time(baseline)} |",
            "| 增量限制 | 仅校验基线，未按 since 过滤；Git 变更合并由 Agent 完成 |",
        ))
    rows.extend(("", "<details>", "<summary>扫描目录</summary>", ""))
    rows.extend(f"- {markdown_code(path)}" for path in directories)
    if not directories:
        rows.append("- 无")
    rows.extend(("", "</details>"))
    return "\n".join(rows)


def rewrite_runtime(output: Path, report: str) -> None:
    output = Path(output)
    if output.is_symlink():
        raise ValueError(f"拒绝写入输出软链: {output}")
    original = read_guide(output) if output.exists() else b""
    block = ("<!-- docs-indexing:begin -->\n" + report + "\n<!-- docs-indexing:end -->").encode("utf-8")
    runtime = list(unfenced_matches(original, RE_RUNTIME_MARKER))
    if runtime and [match.group(1) for match in runtime] != [b"begin", b"end"]:
        raise ValueError("运行块标记须为唯一一对 begin/end，拒绝孤立、嵌套或多对标记")

    protected = []
    stack = []
    for match in unfenced_matches(original, RE_PROTECTED_MARKER):
        owner, kind = match.groups()
        if kind == b"begin":
            stack.append((owner, match.start()))
        elif not stack or stack[-1][0] != owner:
            raise ValueError("OKF/docs-build 保护块标记未正确配对，拒绝更新运行块")
        else:
            _, start = stack.pop()
            protected.append((start, match.end()))
    if stack:
        raise ValueError("OKF/docs-build 保护块未闭合，拒绝更新运行块")

    if runtime:
        start, end = runtime[0].start(), runtime[1].end()
        if any(start < protected_end and protected_start < end
               for protected_start, protected_end in protected):
            raise ValueError("运行块与 OKF/docs-build 保护块重叠，拒绝更新")
        updated = original[:start] + block + original[end:]
    else:
        updated = append_block(original, block)
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(output, updated)


def scan(repo, *, doc_root, mode, depth, output, since=None, rewrite=False, dry_run=False) -> tuple[int, str]:
    """Run one candidate scan; returns (exit_code, report_text)."""
    repo = Path(repo).resolve(strict=True)
    root = repository_path(repo, Path(doc_root))
    output = repository_path(repo, Path(output))
    if output.name != "INDEX-GUIDE.md":
        raise ValueError("输出文件名固定为 INDEX-GUIDE.md")
    baseline = positive_ms(since) if since is not None else 0
    if mode == "incremental":
        if since is None:
            baseline = read_baseline_ms(output)
        if not baseline:
            raise ValueError("incremental 需要有效基线：目标指南首条 HTML 锚点或 --since；可显式选择 full")
    candidates = collect_candidates(root, depth)
    report = runtime_report(type("A", (), {"mode": mode, "depth": depth})(), repo, output, candidates, baseline)
    if rewrite and not dry_run:
        rewrite_runtime(output, report)
        action = "已更新扫描运行块；完成锚点未写入。"
    else:
        action = "dry-run: 只读预览。" if dry_run else "scan-only: 只读扫描。"
    return 0, report + f"\n\n{action}"


_LINK_RE = re.compile(r"\]\(([^)]+)\)")
_HEADING_RE = re.compile(r"^#{1,6}[ \t]+(.+?)\s*$", re.MULTILINE)
_REQUIRED_HEADING_TOKENS = ("概览", "目录结构", "索引边界")


def _guide_headings(text: str) -> list[str]:
    return [match.group(1).strip() for match in _HEADING_RE.finditer(text)]


def _candidate_mentioned(text: str, relative: Path) -> bool:
    posix = relative.as_posix()
    return posix in text or f"./{posix}" in text


def _map_coverage_targets(candidates: list[Path]) -> list[Path]:
    """Document-map coverage is declared markdown range, not every scanned source file."""
    targets = []
    for relative in candidates:
        if relative.name == "INDEX-GUIDE.md":
            continue
        if relative.suffix.lower() != ".md":
            continue
        targets.append(relative)
    return targets


def verify_index_acceptance(guide, *, repo=None, doc_root=None, depth: int = 2) -> dict:
    """Inspect scan range, coverage gaps, links and managed blocks. Never writes."""
    path = Path(guide)
    root = Path(repo).resolve() if repo else path.parent.resolve()
    scan_root = Path(doc_root).resolve() if doc_root else path.parent.resolve()
    candidates: list[Path] = []
    scope_ok = False
    try:
        if (
            path.is_file()
            and path.name == "INDEX-GUIDE.md"
            and scan_root.is_dir()
            and path.resolve().is_relative_to(root)
        ):
            candidates = collect_candidates(scan_root, depth)
            scope_ok = True
    except (OSError, ValueError):
        scope_ok = False
        candidates = []
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    headings = _guide_headings(text)
    heading_ok = all(any(token in heading for heading in headings) for token in _REQUIRED_HEADING_TOKENS)
    coverage_gaps: list[str] = []
    if scope_ok:
        for relative in _map_coverage_targets(candidates):
            if not _candidate_mentioned(text, relative):
                coverage_gaps.append(relative.as_posix())
    coverage_ok = bool(scope_ok and heading_ok and text.strip() and not coverage_gaps)
    links_ok = True
    if text:
        for raw in _LINK_RE.findall(text):
            link = raw.strip().split()[0].strip("<>")
            if not link or link.startswith(("http://", "https://", "mailto:", "#")):
                continue
            relative = link.split("#", 1)[0]
            targets = [root / relative, path.parent / relative]
            if doc_root:
                targets.append(Path(doc_root) / relative)
            if not any(item.exists() for item in targets):
                links_ok = False
                break
    blocks_ok = True
    if text:
        begin = text.count("docs-build:entity-index:begin")
        end = text.count("docs-build:entity-index:end")
        if begin != end or begin > 1:
            blocks_ok = False
        runtime = list(unfenced_matches(text.encode("utf-8"), RE_RUNTIME_MARKER))
        if runtime and [match.group(1) for match in runtime] != [b"begin", b"end"]:
            blocks_ok = False
        _, safe = body_regions(text.encode("utf-8"))
        if not safe:
            blocks_ok = False
    return {
        "writes": False,
        "scope_ok": scope_ok,
        "coverage_ok": coverage_ok,
        "links_ok": links_ok,
        "blocks_ok": blocks_ok,
        "guide": str(path),
        "candidates": [item.as_posix() for item in candidates],
        "coverage_gaps": coverage_gaps,
        "headings": headings,
        "depth": depth,
    }


def advance_scan_baseline(
    path,
    finished_ms: int,
    *,
    coverage_ok: bool,
    links_ok: bool,
    blocks_ok: bool,
    scope_ok: bool,
    repo=None,
    doc_root=None,
    depth: int = 2,
) -> None:
    """Advance the in-document scan baseline only after acceptance checks pass."""
    acceptance = verify_index_acceptance(path, repo=repo, doc_root=doc_root, depth=depth)
    verified = all(acceptance[key] for key in ("coverage_ok", "links_ok", "blocks_ok", "scope_ok"))
    claimed = coverage_ok and links_ok and blocks_ok and scope_ok
    if not (verified and claimed):
        raise ValueError("范围、覆盖、链接与受管区块未全部通过，拒绝推进扫描基线")
    write_anchor(path, positive_ms(finished_ms))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="INDEX-GUIDE 增量锚点读取与显式写入")
    sub = parser.add_subparsers(dest="cmd", required=True)
    reader = sub.add_parser("read-baseline", help="输出首条非代码正文锚点；无锚点输出 0，读取失败非 0 退出")
    reader.add_argument("guide_file")
    writer = sub.add_parser("write-anchor", help="指南完成后写入/更新 HTML 锚点")
    writer.add_argument("guide_file")
    writer.add_argument("--finished-ms", required=True)
    legacy = sub.add_parser("append", help="兼容入口，等同 write-anchor")
    legacy.add_argument("guide_file")
    legacy.add_argument("--finished-ms", required=True)
    for option in ("indexed-at", "mode", "output-path", "summary"):
        legacy.add_argument(f"--{option}", default="")
    for option in ("depth", "since-ms", "file-count", "duration-ms"):
        legacy.add_argument(f"--{option}", type=int, default=0)
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if args.cmd == "read-baseline":
            print(read_baseline_ms(args.guide_file))
        else:
            finished_ms = positive_ms(args.finished_ms)
            timestamp = display_time(finished_ms)
            write_anchor(args.guide_file, finished_ms)
            print(f"已写入完成锚点: {timestamp}")
    except (OSError, ValueError, OverflowError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    return 0


__all__ = [
    "ANCHOR_FMT",
    "DEPTH_ONE",
    "DEPTH_TWO",
    "EXCLUDED_DIRS",
    "EXCLUDED_FILES",
    "EXCLUDED_SUFFIXES",
    "RE_HTML_MS",
    "RE_PROTECTED_MARKER",
    "RE_RUNTIME_MARKER",
    "append_block",
    "atomic_write",
    "body_regions",
    "collect_candidates",
    "display_time",
    "main",
    "markdown_code",
    "positive_ms",
    "read_baseline_ms",
    "read_guide",
    "repository_path",
    "rewrite_runtime",
    "runtime_report",
    "advance_scan_baseline",
    "scan",
    "unfenced_matches",
    "verify_index_acceptance",
    "write_anchor",
]
