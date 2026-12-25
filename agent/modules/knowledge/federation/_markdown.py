"""联邦 Markdown 正式实体读取与正文解析。"""
from __future__ import annotations

import re

from modules.knowledge.instance.document.markdown import iter_bundle_markdown_files, parse_frontmatter


def iter_v2_entities(root):
    for path in iter_bundle_markdown_files(root / "knowledge"):
        metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        meta = metadata.get("ontology")
        if isinstance(meta, dict) and meta.get("model_version") == "v2":
            yield path, meta, body


def strip_code_spans(paragraph: str) -> str:
    """只配对完整且等长的反引号串；代码外的转义反引号不作为起点。"""
    runs = list(re.finditer(r"`+", paragraph))
    pieces = []
    cursor = 0
    index = 0
    while index < len(runs):
        opening = runs[index]
        before = paragraph[:opening.start()]
        backslashes = len(before) - len(before.rstrip("\\"))
        if backslashes % 2:
            index += 1
            continue
        closing = next(
            (other for other in range(index + 1, len(runs))
             if len(runs[other].group()) == len(opening.group())),
            None,
        )
        if closing is None:
            index += 1
            continue
        pieces.extend((paragraph[cursor:opening.start()], " "))
        cursor = runs[closing].end()
        index = closing + 1
    pieces.append(paragraph[cursor:])
    return "".join(pieces)


def prose_only(text: str, keep_inline_code: bool = False) -> str:
    """排除 fenced code 与行内代码，避免将 Markdown 写法示例当作链接。"""
    lines = []
    fence = ""
    for line in text.splitlines(keepends=True):
        match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line.rstrip())
        if fence:
            if match:
                token, rest = match.groups()
                if token[0] == fence[0] and len(token) >= len(fence) and not rest.strip():
                    fence = ""
            lines.append("\n")
        elif match:
            token, rest = match.groups()
            if token[0] == "~" or "`" not in rest:
                fence = token
                lines.append("\n\n")
            else:
                lines.append(line)
        else:
            lines.append(line)
    text = "".join(lines)
    if keep_inline_code:
        return text
    # 空行分隔 Markdown 段落，未闭合代码不能吞掉后续段落的链接。
    return "\n\n".join(strip_code_spans(part) for part in re.split(r"\n[ \t]*\n", text))
