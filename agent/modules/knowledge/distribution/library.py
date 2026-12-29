"""Shared instance guards and committed templates."""
from pathlib import Path
import os
import subprocess

from modules.core.foundation.common.filesystem import transaction as tx
from .publishing import LAYERS


def doc_name(name):
    if not Path(name).parts or Path(name).parts[0] in {".git", ".agents", ".agent-install", "manifest.lock"}:
        raise ValueError("无效文档目录")
    tx.checked(Path("."), name)
    return name


def config(root):
    path = root / ".docsconfig"
    if path.is_symlink() or root.is_symlink():
        raise ValueError("拒绝链接身份")
    values = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            if key.strip() in values:
                raise ValueError("重复身份字段")
            values[key.strip()] = value.strip()
    if not values.get("LIBRARY_ID") or not values.get("SOURCE") or values.get("KNOWLEDGE_TYPE") not in (*LAYERS, "meta"):
        raise ValueError("库身份不完整")
    tx.checked(root, doc_name(values["DOC_DIR"]) + "/DESIGN.md")
    return values


def template(source, commit, layer, *, historical_names=None):
    layer = "enterprise" if layer == "meta" else layer
    if layer not in LAYERS:
        raise ValueError("非法层级")
    layer = (historical_names or {}).get(layer, layer)
    git = ["git", "-C", str(source)]
    rows = subprocess.check_output([*git, "ls-tree", "-rz", commit, "--", layer])
    blobs = {}
    for row in rows.split(b"\0"):
        if not row:
            continue
        info, path = row.split(b"\t", 1)
        mode, kind, oid = info.split()
        name = os.fsdecode(path).split("/", 1)[1]
        if Path(name).parts[0] in {".git", ".agent-install", ".agents", "manifest.lock"}:
            continue
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError(f"非法模板文件: {name}")
        blobs[name] = (oid, int(mode, 8) & 0o777)
    raw = subprocess.check_output([*git, "cat-file", "--batch"],
                                  input=b"".join(oid + b"\n" for oid, _ in blobs.values()))
    result = {}
    offset = 0
    for name, (oid, mode) in blobs.items():
        end = raw.index(b"\n", offset)
        actual, kind, size = raw[offset:end].split()
        if actual != oid or kind != b"blob":
            raise ValueError("模板对象不符")
        offset = end + 1
        result[name] = tx.File(raw[offset:offset + int(size)], mode)
        offset += int(size) + 1
    return result


# Only these paths have a known reconstruction source. Directory names alone
# never establish ownership of user content.
GENERATED = {"INDEX-GUIDE.md"}
MANAGED = GENERATED | {"DESIGN.md", "README.md", "knowledge/README.md"} | {
    f"knowledge/{view}/README.md"
    for view in ("business", "product", "application", "data", "technical")
}


def instance_snapshot(root, doc, names):
    paths = {".docsconfig", ".kb-upgrade-pending.json", *names}
    for path in (root / doc).rglob("*"):
        if path.is_symlink() or path.is_file():
            paths.add(str(path.relative_to(root)))
    return tx.snapshot(root, sorted(paths))


def check_worktree(root, paths=(), *, allowed=()):
    """Standalone consumers need no Git. In Git, only this pending batch may differ."""
    root = Path(root)
    if not os.path.lexists(root / ".git"):
        return
    git = ["git", "--no-optional-locks", "-C", str(root)]
    status = subprocess.check_output([*git, "status", "--porcelain", "-z", "--no-renames",
                                      "--untracked-files=all"])
    for row in status.split(b"\0"):
        if row and (os.fsdecode(row[3:]) not in allowed or row[:2] not in (b" M", b"??")):
            raise ValueError(f"工作区不干净: {os.fsdecode(row)}")
    if paths:
        result = subprocess.run([*git, "check-ignore", "-z", "--stdin"], capture_output=True,
                                input=b"".join(os.fsencode(p) + b"\0" for p in paths))
        if result.returncode != 1:
            raise ValueError(f"忽略路径冲突或检查失败: {os.fsdecode(result.stdout or result.stderr)}")
