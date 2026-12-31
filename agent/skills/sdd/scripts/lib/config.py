"""Project preferences only. Selection never authorizes a migration or merge."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import yaml

from .evidence import TicketLoader


def _path(workspace):
    path = Path(workspace) / ".sdd/config.yaml"
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("项目配置路径不能是软链")
    return path


def _snapshot(path):
    try:
        return path.stat().st_mtime_ns, sha256(path.read_bytes()).digest()
    except FileNotFoundError:
        return None


def _validate(data):
    if not isinstance(data, dict) or data.keys() - {"framework", "target_branch"}:
        raise ValueError("仅接受项目框架和目标分支")
    if "framework" in data and data["framework"] not in ("tospec", "openspec", "speckit", "custom"):
        raise ValueError("未知框架")
    if "target_branch" in data:
        branch = data["target_branch"]
        if (not isinstance(branch, str) or branch.startswith("-") or branch == "HEAD"
                or subprocess.run(["git", "check-ref-format", "refs/heads/" + branch]).returncode):
            raise ValueError("无效目标分支")
    return data


def load_preferences(workspace):
    path = _path(workspace)
    if not path.exists():
        return {}
    try:
        return _validate(yaml.load(path.read_bytes(), Loader=TicketLoader))
    except yaml.YAMLError as error:
        raise ValueError("项目配置格式错误") from error


def select_framework(workspace, *, requested=None, current=None):
    for name in (requested, current):
        if name is not None:
            _validate({"framework": name})
    if current is not None and requested is not None and current != requested:
        raise ValueError("先确认框架迁移方案并核实迁移结果")
    return current or requested or load_preferences(workspace).get("framework", "tospec")


def save_preferences(workspace, changes, *, confirmed=False):
    if confirmed is not True:
        raise PermissionError("保存项目偏好前须确认")
    path = _path(workspace)
    before = _snapshot(path)
    data = load_preferences(workspace) | _validate(changes)
    content = yaml.safe_dump(data, allow_unicode=True).encode()
    path.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        candidate = Path(directory) / path.name
        candidate.write_bytes(content)
        expected = _snapshot(candidate)
        if _snapshot(_path(workspace)) != before:
            raise RuntimeError("项目配置已外改")
        candidate.replace(path)
    if _snapshot(_path(workspace)) != expected or path.read_bytes() != content:
        raise RuntimeError("项目配置写后核验失败")
