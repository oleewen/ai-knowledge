"""Read-only framework selection in the installed skill."""
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
try:
    from modules.core.foundation.common.markdown import parse_markdown
    from modules.core.foundation.common.yaml import loads
finally:
    sys.path.pop(0)

ROOT = Path(__file__).absolute().parents[2]


def select_framework(*, requested=None, current=None, project=None, root=ROOT):
    if current is not None and requested is not None and current != requested:
        raise ValueError("先确认框架迁移方案并核实迁移结果")
    key = next((x for x in (current, requested, project) if x is not None), "tospec")
    framework_name(key, root=root)
    return key


def _directory(root):
    refs = Path(root) / "references"
    pages = refs / "frameworks"
    if Path(root).is_symlink() or refs.is_symlink() or pages.is_symlink() or not pages.is_dir():
        raise ValueError("框架声明目录缺失或为软链")
    return pages


def framework_name(key, *, root=ROOT):
    """Validate a selected identity without loading other adapters."""
    if not isinstance(key, str) or key == "custom" or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key):
        raise ValueError("无效或已停用的框架，请重新选择")
    path = _directory(root) / f"{key}.md"
    aliases = [p.name for p in path.parent.iterdir() if p.name.casefold() == path.name]
    if aliases != [path.name]:
        raise ValueError(f"框架声明缺失或文件名冲突：{key}")
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"框架声明缺失或为软链：{key}")
    lines = []
    with path.open("rb") as source:
        if os.fstat(source.fileno()).st_nlink > 1:
            raise ValueError(f"框架声明为硬链接：{key}")
        for line in source:
            lines.append(line)
            if len(lines) > 1 and line.rstrip() in (b"---", b"..."):
                break
    parsed = parse_markdown(b"".join(lines))
    if not parsed["excluded"] or parsed["excluded"][0]["kind"] != "frontmatter" or parsed["diagnostics"]:
        raise ValueError(f"框架声明头无效：{key}")
    data = loads(b"".join(lines[1:-1]).decode("utf-8"), string_keys=True)
    if not isinstance(data, dict) or data.get("id") != key:
        raise ValueError(f"框架 id 与文件名不符：{key}")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"框架缺少名称：{key}")
    return name.strip()


def list_frameworks(*, root=ROOT):
    """Return valid names by id and diagnostics by filename."""
    names, errors = {}, {}
    for path in sorted(_directory(root).iterdir()):
        if path.name == "custom.md" or path.suffix.lower() != ".md":
            continue
        try:
            names[path.stem] = framework_name(path.stem, root=root)
        except (ValueError, OSError) as error:
            errors[path.name] = str(error)
    return names, errors
