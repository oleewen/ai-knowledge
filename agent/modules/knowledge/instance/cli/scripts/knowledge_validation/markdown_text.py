"""只读 Markdown 链接与锚点纯函数。供校验核心使用，不进入命令行入口。"""
import html
import re
import unicodedata
from html.parser import HTMLParser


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


LABEL = re.compile(r"(?<!\\)\[((?:\\.|[^\[\]\\]|\[[^\[\]]*\])*)\]")


def markdown_body(text: str, keep_inline_code: bool = False) -> str:
    """根/四层模式：不把 frontmatter、注释与代码示例当正文。"""
    text = re.sub(r"\A---\s*\n.*?\n---\s*(?:\n|$)", "\n", text, count=1, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = prose_only(text, keep_inline_code)
    lines = []
    indented = False
    in_list = False
    previous_blank = True
    for line in text.splitlines(keepends=True):
        list_item = re.match(r"^ {0,3}(?:[-+*]|\d+[.)])[ \t]+", line)
        if list_item:
            in_list = True
        elif line.strip() and not line.startswith((" ", "\t")):
            in_list = False
        is_indented = line.startswith(("    ", "\t"))
        if is_indented and not in_list and (previous_blank or indented):
            lines.append("\n")
            indented = True
        else:
            lines.append(line)
            if line.strip():
                indented = False
        previous_blank = not line.strip()
    return "".join(lines)


def destination(text: str, start: int) -> tuple[str, int]:
    """读取 Markdown 目标，保留平衡括号；返回目标与其后的偏移。"""
    index = start
    if index < len(text) and text[index] == "<":
        end = text.find(">", index + 1)
        if end != -1:
            return text[index + 1:end], end + 1
        return "", start
    depth = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            index += 2
            continue
        if char.isspace() or (char == ")" and depth == 0):
            break
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        index += 1
    return text[start:index], index


def reference_key(label: str) -> str:
    return " ".join(label.split()).casefold()


def link_definitions(text: str) -> tuple[str, dict[str, str]]:
    definitions: dict[str, str] = {}

    def define(match: re.Match) -> str:
        target, _ = destination(match[2].lstrip(), 0)
        definitions.setdefault(reference_key(match[1]), target)
        return "\n"

    text = re.sub(r"^ {0,3}\[([^\]\n]+)\]:[ \t]*(?:\n[ \t]*)?([^\n]+)$", define, text, flags=re.M)
    return text, definitions


def inline_links(text: str, definitions: dict[str, str]):
    """产出有效链接的文本范围、显示标签与目标；供链接检查和标题文本共用。"""
    cursor = 0
    while match := LABEL.search(text, cursor):
        end = match.end()
        target = None
        if text[end:end + 1] == "(":
            start = end + 1
            while start < len(text) and text[start].isspace():
                start += 1
            target, end_target = destination(text, start)
            # 可选标题不属于路径；无闭合括号不是有效的行内链接。
            tail = re.match(r'''\s*(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\))?\s*\)''', text[end_target:])
            if tail:
                end = end_target + tail.end()
            else:
                target = None
        elif text[end:end + 1] == "[":
            closing = text.find("]", end + 1)
            if closing != -1:
                key = text[end + 1:closing] or match[1]
                target = definitions.get(reference_key(key))
                end = closing + 1
        else:
            target = definitions.get(reference_key(match[1]))
        if target is not None:
            yield match.start(), end, match[1], target
        cursor = end


def markdown_links(text: str) -> list[str]:
    """提取行内/引用式链接；裸路径和未定义的 [标签] 是普通文本。"""
    text, definitions = link_definitions(markdown_body(text))
    targets = []
    for _, _, _, target in inline_links(text, definitions):
        targets.append(html.unescape(re.sub(r"\\([!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])", r"\1", target)))
    return targets


def heading_slug(title: str, definitions: dict[str, str]) -> str:
    """仓库采用的 GitHub 风格标题锚点：内联文本、小写、去标点、空格转连字符。"""
    protected = []

    def protect(value: str) -> str:
        protected.append(value)
        return f"\x00{len(protected) - 1}\x00"

    # 代码内的 HTML、下划线及实体保持字面文本，不走后面的格式清理。
    def code(match: re.Match) -> str:
        value = match[2].replace("\n", " ")
        if value.startswith(" ") and value.endswith(" ") and value.strip():
            value = value[1:-1]
        return protect(value)

    title = re.sub(r"(?<![\\`])(`+)(?!`)(.+?)(?<!`)\1(?!`)", code, title)
    pieces = []
    cursor = 0
    for start, end, label, _ in inline_links(title, definitions):
        pieces.extend((title[cursor:start], label))
        cursor = end
    pieces.append(title[cursor:])
    title = "".join(pieces)
    title = re.sub(r"<[^>]*>", "", title)
    title = re.sub(r"\\([!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])", lambda m: protect(m[1]), title)
    title = re.sub(r"(?<!\w)__([^_]+)__(?!\w)", r"\1", title)
    title = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", title)
    title = html.unescape(title).replace("*", "").replace("~", "")
    title = re.sub("\x00([0-9]+)\x00", lambda m: protected[int(m[1])], title).lower()
    return "".join(
        char for char in title
        if char in " _-" or unicodedata.category(char)[0] in "LNM"
    ).replace(" ", "-")


class ExplicitAnchors(HTMLParser):
    """按完整属性名读取 HTML 锚点，不接受 data-id 等后缀碰巧相同的属性。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is not None and (name == "id" or (tag == "a" and name == "name")):
                self.ids.add(value)


def markdown_anchors(text: str) -> set[str]:
    text = markdown_body(text, keep_inline_code=True)
    text, definitions = link_definitions(text)
    # HTML id/name 区分大小写；行内代码中的 HTML 不创建锚点。
    explicit = ExplicitAnchors()
    explicit.feed(prose_only(text))
    generated = set()
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^ {0,3}#{1,6}(?:[ \t]+(.*?)|[ \t]*)$", line)
        if match:
            title = re.sub(r"[ \t]+#+[ \t]*$", "", match[1] or "").strip()
        elif index + 1 < len(lines) and line.strip() and re.fullmatch(r" {0,3}(?:=+|-+)[ \t]*", lines[index + 1]):
            title = line.strip()
        else:
            continue
        slug = heading_slug(title, definitions)
        unique = slug
        count = 0
        while unique in generated:
            count += 1
            unique = f"{slug}-{count}"
        generated.add(unique)
    return explicit.ids | generated
