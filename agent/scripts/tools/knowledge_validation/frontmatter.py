"""Strict reader for the project's constrained YAML frontmatter profile.

Supported values are scalar values, inline lists, and exactly one nested mapping
level whose values are scalar or inline lists. Unsupported YAML constructs fail
explicitly; they never become string values.
"""
from __future__ import annotations

import json
import re

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)
_KEY_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*):(?:\s+(.*))?")
_INTEGER_RE = re.compile(r"[-+]?(?:0|[1-9][0-9_]*)")
_NUMBER_RE = re.compile(r"[-+]?(?:\d[\d_]*(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")


def strip_comment(value):
    quote = None
    escaped = False
    for i, char in enumerate(value):
        if quote:
            if escaped:
                escaped = False
            elif char == '\\' and quote == '"':
                escaped = True
            elif char == quote:
                quote = None
        elif char in ('"', "'") and (i == 0 or value[i - 1] in ' [,'):
            quote = char
        elif char == '#' and (i == 0 or value[i - 1].isspace()):
            return value[:i].rstrip()
    if quote:
        raise ValueError('未闭合 YAML 引号')
    return value.strip()


def scalar(raw):
    value = strip_comment(raw.strip())
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
        except ValueError as exc:
            raise ValueError('无效双引号字符串或不支持的 YAML 转义') from exc
        if not isinstance(parsed, str):
            raise ValueError('预期字符串')
        return parsed
    if value.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", value):
            raise ValueError('无效单引号字符串')
        return value[1:-1].replace("''", "'")
    if value.startswith('['):
        if not value.endswith(']'):
            raise ValueError('未闭合 YAML 列表')
        inner = value[1:-1]
        parts = []
        current = ''
        quote = None
        escaped = False
        for char in inner:
            if quote:
                current += char
                if escaped:
                    escaped = False
                elif char == '\\' and quote == '"':
                    escaped = True
                elif char == quote:
                    quote = None
            elif char in ('"', "'"):
                quote = char
                current += char
            elif char == ',':
                parts.append(current)
                current = ''
            else:
                current += char
        if quote:
            raise ValueError('未闭合列表引号')
        if current.strip():
            parts.append(current)
        parsed = [scalar(part) for part in parts]
        if any(isinstance(item, list) for item in parsed):
            raise ValueError('不支持嵌套列表；使用单层行内列表')
        return parsed
    if not value or value.lower() in ('null', '~'):
        return None
    if value.lower() in ('true', 'false', 'yes', 'no', 'on', 'off'):
        return value.lower() in ('true', 'yes', 'on')
    if _INTEGER_RE.fullmatch(value):
        return int(value.replace('_', ''))
    if _NUMBER_RE.fullmatch(value):
        return float(value.replace('_', ''))
    if value.startswith(('{', '}', '&', '*', '!', '|', '>', '@', '`', ']', '%')) or ': ' in value:
        raise ValueError('不支持 YAML 映射、锚点、标签或块标量；使用单行字符串/行内列表')
    return value


def _field(line):
    match = _KEY_RE.fullmatch(line)
    if not match:
        raise ValueError('frontmatter 仅支持字段、单行标量与单层映射')
    return match.group(1), match.group(2)


def parse(block):
    """Parse a constrained frontmatter block into a dictionary.

    Indentation is significant. A field with no value starts one nested mapping
    at exactly two spaces. Any deeper indentation or nested empty value fails.
    """
    meta = {}
    nested_key = None
    for raw_line in block.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith('#'):
            continue
        if '\t' in raw_line[:len(raw_line) - len(raw_line.lstrip())]:
            raise ValueError('frontmatter 禁止使用制表符缩进')
        indent = len(raw_line) - len(raw_line.lstrip(' '))
        content = raw_line[indent:]
        if indent == 0:
            key, value = _field(content)
            if key in meta:
                raise ValueError(f'重复 YAML 字段: {key}')
            if value is None or not value.strip():
                meta[key] = {}
                nested_key = key
            else:
                meta[key] = scalar(value)
                nested_key = None
            continue
        if indent != 2 or nested_key is None or not isinstance(meta.get(nested_key), dict):
            raise ValueError('frontmatter 仅支持一层、两个空格缩进的嵌套映射')
        key, value = _field(content)
        mapping = meta[nested_key]
        if key in mapping:
            raise ValueError(f'重复 YAML 字段: {nested_key}.{key}')
        if value is None or not value.strip():
            raise ValueError('frontmatter 嵌套映射禁止再嵌套')
        mapping[key] = scalar(value)
    return meta
