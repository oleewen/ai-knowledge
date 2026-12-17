"""按清单名解析包内导出，并识别 Markdown 正文区域。

resolve_export 每次从传入的根重新扫描 modules/ 与 skills/，不缓存跨根路径。
包位置由 manifest.yaml 的 name 决定，不按固定父目录层数猜测。
导出的真实路径必须留在该清单所在目录内，且留在传入根的真实路径内；指向包外或另一安装的软链拒绝。
根上的 modules 或 skills 本身是软链时不进入。读不了的相邻清单跳过，不挡住有效包。
body_regions 保持索引脚本原有返回结构。
"""
from __future__ import annotations

import os
from pathlib import Path
import re

import yaml


RE_FENCE = re.compile(rb"^ {0,3}(`{3,}|~{3,})([^\r\n]*)\r?\n?$")
RE_QUOTE_PREFIX = re.compile(rb"^ {0,3}>[ \t]?")
RE_LIST_PREFIX = re.compile(rb"^( {0,3}(?:[-+*]|[0-9]{1,9}[.)]))( +|(?=\r?\n?$))")
RE_PARAGRAPH_BREAK = re.compile(
    rb"^ {0,3}(?:#{1,6}(?:[ \t]|$)|(?:=+|-+)[ \t]*$|"
    rb"(?:\*[ \t]*){3,}$|(?:_[ \t]*){3,}$|(?:-[ \t]*){3,}$|"
    rb"<(?:!--|\?|![A-Z]|!\[CDATA\[)|"
    rb"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|"
    rb"dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|"
    rb"h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|"
    rb"optgroup|option|p|param|pre|script|search|section|style|summary|table|tbody|td|textarea|"
    rb"tfoot|th|thead|title|tr|track|ul)(?:[ \t/>]|$))", re.IGNORECASE,
)


class ExportResolveError(ValueError):
    """导出不能解析为包目录内的真实路径。"""


def resolve_export(root, package, key) -> Path:
    """返回 package 清单里 key 对应的包内真实路径。"""
    root_path = Path(root)
    wanted = str(package)
    export_key = str(key)
    matches = []
    for manifest in _iter_manifests(root_path):
        try:
            data = _load_manifest(manifest)
        except ExportResolveError:
            continue
        if str(data.get("name") or "") == wanted:
            matches.append((manifest, data))
    if not matches:
        raise ExportResolveError(f"未找到包: {wanted}")
    if len(matches) > 1:
        raise ExportResolveError(f"重复包名: {wanted}")
    manifest, data = matches[0]
    exports = data.get("exports") or {}
    if not isinstance(exports, dict) or export_key not in exports:
        raise ExportResolveError(f"未声明导出: {wanted}:{export_key}")
    relative = exports[export_key]
    if not isinstance(relative, str) or not relative.strip():
        raise ExportResolveError(f"导出路径无效: {wanted}:{export_key}")
    relative_path = Path(relative)
    if relative_path.is_absolute():
        raise ExportResolveError(f"导出越出包目录: {wanted}:{export_key}")
    package_dir = manifest.parent
    package_real = package_dir.resolve()
    try:
        resolved = (package_dir / relative_path).resolve(strict=True)
    except OSError as exc:
        raise ExportResolveError(f"导出不存在: {wanted}:{export_key}") from exc
    try:
        resolved.relative_to(package_real)
    except ValueError as exc:
        raise ExportResolveError(f"导出越出包目录: {wanted}:{export_key}") from exc
    try:
        resolved.relative_to(root_path.resolve())
    except ValueError as exc:
        raise ExportResolveError(f"导出越出安装根: {wanted}:{export_key}") from exc
    return resolved


def _iter_manifests(root: Path):
    for tree_name in ("modules", "skills"):
        base = root / tree_name
        if base.is_symlink() or not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            current = Path(dirpath)
            dirnames[:] = [name for name in dirnames if not (current / name).is_symlink()]
            if "manifest.yaml" not in filenames:
                continue
            manifest = current / "manifest.yaml"
            if manifest.is_file():
                yield manifest


def _load_manifest(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ExportResolveError(f"清单无法读取: {path}") from exc
    if not isinstance(data, dict):
        raise ExportResolveError(f"清单无法读取: {path}")
    return data


def is_paragraph_line(line: bytes) -> bool:
    """Identify text that can lazily continue a list or blockquote paragraph."""
    line = line.rstrip(b"\r\n")
    if not line.strip() or RE_PARAGRAPH_BREAK.match(line) or RE_QUOTE_PREFIX.match(line):
        return False
    if match := RE_FENCE.match(line):
        ticks, remainder = match.groups()
        if ticks[:1] != b"`" or b"`" not in remainder:
            return False
    if match := RE_LIST_PREFIX.match(line):
        marker = match.group(1).lstrip()
        # Only nonempty bullets and ordered items starting at 1 interrupt paragraphs.
        if line[match.end():].strip() and (len(marker) == 1 or marker in (b"1.", b"1)")):
            return False
    return True


def body_regions(content: bytes) -> tuple[list[tuple[int, int]], bool]:
    """Locate body bytes outside metadata and code; report safe EOF appends."""
    offset = 0
    section_start = 0
    fence = None
    # Zero denotes a blockquote; positive widths are list continuation indents.
    containers: list[int] = []
    paragraph_open = False
    indented_code = False
    in_frontmatter = False
    regions = []
    for line_number, line in enumerate(content.splitlines(keepends=True)):
        if line_number == 0 and line.removeprefix(b"\xef\xbb\xbf").strip() == b"---":
            in_frontmatter = True
            offset += len(line)
            continue
        if in_frontmatter:
            offset += len(line)
            if line.rstrip(b" \t\r\n") in (b"---", b"..."):
                in_frontmatter = False
                section_start = offset
            continue

        line_size = len(line)
        line = line.expandtabs(4)
        continued = []
        for width in containers:
            if width == 0:
                prefix = RE_QUOTE_PREFIX.match(line)
                if prefix is None:
                    break
                line = line[prefix.end():]
            elif line.strip():
                if not line.startswith(b" " * width):
                    break
                line = line[width:]
            continued.append(width)
        # A sibling item may start at any number, unlike a new list interrupting
        # an ordinary paragraph. It starts its own paragraph/code state.
        sibling_item = (len(continued) < len(containers)
                        and containers[len(continued)] > 0
                        and RE_LIST_PREFIX.match(line) is not None)
        if sibling_item:
            paragraph_open = False
        lazy = (fence is None and paragraph_open and len(continued) < len(containers)
                and is_paragraph_line(line))
        if lazy:
            continued = containers
        # Leaving any enclosing item or quote also ends its fenced example.
        if fence is not None and len(continued) < len(containers):
            fence = None
            section_start = offset
        containers = continued
        if fence is None and not lazy:
            while True:
                if prefix := RE_QUOTE_PREFIX.match(line):
                    containers.append(0)
                    line = line[prefix.end():]
                    paragraph_open = False
                elif prefix := RE_LIST_PREFIX.match(line):
                    if paragraph_open and is_paragraph_line(line):
                        break
                    marker, padding = prefix.groups()
                    # Five or more spaces leave indented content after one separator.
                    width = len(marker) + (len(padding) if 1 <= len(padding) <= 4 else 1)
                    containers.append(width)
                    line = line[width:]
                    paragraph_open = False
                else:
                    break
        # Indented code cannot interrupt a paragraph. Container indentation has
        # already been removed, so list continuation text remains body content.
        if fence is None:
            if (line.startswith(b"    ") and not paragraph_open
                    or indented_code and not line.strip()):
                regions.append((section_start, offset))
                section_start = offset + line_size
                indented_code = True
                paragraph_open = False
                offset += line_size
                continue
            indented_code = False
        match = RE_FENCE.match(line)
        if match:
            ticks, remainder = match.groups()
            if fence is None:
                if ticks[:1] != b"`" or b"`" not in remainder:
                    regions.append((section_start, offset))
                    fence = ticks
            elif (ticks[:1] == fence[:1]
                  and len(ticks) >= len(fence) and not remainder.strip()):
                fence = None
                section_start = offset + line_size
        paragraph_open = (fence is None and is_paragraph_line(line)
                          and (paragraph_open or not line.startswith(b"    ")))
        offset += line_size
    safe_append = fence is None and not in_frontmatter
    if safe_append:
        regions.append((section_start, len(content)))
    return regions, safe_append
