"""Federation-local context snapshot and docsconfig resolution.

Kept inside the Federation package so the read-only topology never imports
``dev/`` tooling. Mirrors the shared resolver's observable behavior for the
fields Federation needs: layer, doc root, revision and change detection.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[1]
LAYERS = frozenset({"application", "system", "business", "enterprise"})


def contained(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git_info(path) -> dict:
    result = {}
    for key, args in (("commit", ["rev-parse", "HEAD"]), ("version", ["describe", "--tags", "--always"])):
        proc = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)
        result[key] = proc.stdout.strip() if proc.returncode == 0 else None
    return result


class Snapshot:
    """Read-once snapshot: records digests and reports later changes."""

    def __init__(self):
        self.files: dict[str, str] = {}
        self.absent: set[str] = set()
        self.inventories: dict[str, set[str]] = {}

    def read(self, path) -> str:
        path = Path(path).resolve()
        raw = path.read_bytes()
        self.files.setdefault(str(path), digest(raw))
        return raw.decode("utf-8")

    def observe_optional(self, path):
        path = Path(path).resolve()
        if path.is_file():
            return self.read(path)
        self.absent.add(str(path))
        return None

    def inventory(self, root, paths) -> None:
        self.inventories[str(root)] = set(map(str, paths))

    def changed(self) -> list[str]:
        changed = [name for name in self.absent if Path(name).exists()]
        if self.inventories:
            for root, expected in self.inventories.items():
                actual = set()
                for current, dirnames, filenames in os.walk(root, followlinks=False):
                    dirnames[:] = sorted(
                        name for name in dirnames
                        if not name.startswith(".") and not (Path(current) / name).is_symlink()
                    )
                    for name in sorted(filenames):
                        if name.endswith(".md"):
                            actual.add(str(Path(current) / name))
                if expected != actual:
                    changed.append(root)
        for name, expected in self.files.items():
            try:
                actual_digest = digest(Path(name).read_bytes())
            except OSError:
                actual_digest = None
            if actual_digest != expected:
                changed.append(name)
        return changed


def resolve(start, bundle=None, layer=None, snapshot=None) -> dict:
    """Resolve a bundle's layer and doc root from ``.docsconfig``.

    Reads the configuration file directly (no shell evaluation); the shared
    Foundation resolver's precedence and validation rules are preserved.
    """
    start = Path(start).resolve()
    cfg = next((p / ".docsconfig" for p in (start, *start.parents) if (p / ".docsconfig").is_file()), None)
    if cfg is None:
        raise ValueError("缺少 .docsconfig；不能猜测文档根")
    if snapshot is not None:
        snapshot.read(cfg)
    values: dict[str, str] = {}
    for line in cfg.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z_]+)=(.*)$", line.strip())
        if match:
            values[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    repo_dir = values.get("REPO_DIR", "")
    doc_dir = values.get("DOC_DIR", "")
    agent_root = values.get("AGENT_ROOT", "")
    agent_dir = values.get("AGENT_DIR", "")
    kind = values.get("KNOWLEDGE_TYPE", "")
    if not repo_dir or not doc_dir:
        raise ValueError(".docsconfig 缺少 REPO_DIR 或 DOC_DIR")
    if not agent_root or not agent_dir:
        raise ValueError(".docsconfig 缺少 AGENT_ROOT 或 AGENT_DIR")
    if Path(agent_dir).is_absolute() or ".." in Path(agent_dir).parts or agent_dir in {".", ""}:
        raise ValueError("AGENT_DIR 必须为不越界的相对路径")
    workspace = _workspace(Path(agent_root).expanduser() / agent_dir)
    repo = (workspace / repo_dir).resolve()
    if not kind or kind not in LAYERS | {"meta"}:
        raise ValueError("KNOWLEDGE_TYPE 非法或缺失")
    if kind == "meta":
        if not bundle:
            raise ValueError("元库必须显式指定 --docs-dir")
        inferred = Path(bundle).name
        if inferred not in LAYERS:
            raise ValueError("元库 docs-dir 末级目录必须是 application/system/business/enterprise")
        if layer and layer != inferred:
            raise ValueError("--layer 与 docs-dir 推断的逻辑层冲突")
        layer = inferred
    elif layer and layer != kind:
        raise ValueError("--layer 与 .docsconfig 逻辑层冲突")
    layer = layer or kind
    if layer not in LAYERS:
        raise ValueError("逻辑层非法")
    doc_abs = Path(doc_dir) if Path(doc_dir).is_absolute() else repo / doc_dir
    doc_abs = doc_abs.resolve()
    target = Path(bundle) if bundle else doc_abs
    if not target.is_absolute():
        target = repo / target
    target = target.resolve()
    if not contained(target, repo) or not target.is_dir():
        raise ValueError("bundle 不存在或越出配置仓库")
    if any(part.startswith(".") for part in target.relative_to(repo).parts):
        raise ValueError("隐藏目录不能作为知识校验目标")
    return {
        "repo": str(repo), "bundle": str(target), "doc_dir": str(doc_abs), "layer": layer,
        "knowledge_type": kind, "agent_root": agent_root, "agent_dir": agent_dir,
        "workspace": str(workspace), "config": str(cfg), "source_revision": git_info(repo),
    }


def _workspace(agent_root: Path) -> Path:
    configs = agent_root / "configs"
    if not configs.is_file():
        raise ValueError(f"未找到工作区文件: {configs}")
    for line in configs.read_text(encoding="utf-8").splitlines():
        if line.startswith("WORK_SPACE="):
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            path = Path(value).expanduser()
            if not path.is_absolute():
                raise ValueError(f"WORK_SPACE 必须是绝对路径或 ~/ 路径: {configs}")
            return path.resolve()
    raise ValueError(f"工作区文件缺少 WORK_SPACE: {configs}")


__all__ = ["LAYERS", "Snapshot", "contained", "digest", "git_info", "resolve"]
