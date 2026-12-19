"""模块源码布局检查。"""
from pathlib import Path
from ..packaging import identity, load


def check_module(root):
    root = Path(root).resolve()
    data = load(root)
    key = identity(data["kind"], data["name"])
    suffix = ("modules", *data["name"].split("/"))
    if key[0] != "module" or root.parts[-len(suffix):] != suffix:
        raise ValueError(f"module path mismatch: {root}")
    if not (root / "README.md").is_file() or not any((root / "tests").glob("test_*.py")):
        raise ValueError(f"missing README or package tests: {root}")
    return key
