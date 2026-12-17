"""Read-only registered federation traversal, scoped identity catalog and consumption view.

遍历实现在 read_model。本模块与 core 互不导入。
"""
from .read_model import (
    CHILD,
    PARENT,
    World,
    for_bundle,
    link_scalar,
    parse_entries,
    read_records,
)
