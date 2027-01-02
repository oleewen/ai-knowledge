"""Project preferences only. Selection never authorizes a migration or merge."""
from pathlib import Path
import sys

# Direct callers start with only the skill root on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
try:
    from modules.core.foundation.common import filesystem, git, yaml
finally:
    sys.path.pop(0)


_CONFIG = ".sdd/config.yaml"


def _path(workspace):
    path = Path(workspace) / _CONFIG
    if Path(workspace).is_symlink() or path.parent.is_symlink() or path.is_symlink():
        raise ValueError("项目配置路径不能是软链")
    return path


def _validate(workspace, data):
    if not isinstance(data, dict) or data.keys() - {"framework", "target_branch"}:
        raise ValueError("仅接受项目框架和目标分支")
    if "framework" in data and data["framework"] not in ("tospec", "openspec", "speckit", "custom"):
        raise ValueError("未知框架")
    if "target_branch" in data:
        branch = data["target_branch"]
        if not isinstance(branch, str) or not git.valid_branch_name(workspace, branch):
            raise ValueError("无效目标分支")
    return data


def _read(workspace):
    path = _path(workspace)
    try:
        path.parent.stat()
        identity, raw = filesystem.read_identity(workspace, _CONFIG)
    except FileNotFoundError:
        return None, {}
    except filesystem.Conflict as error:
        raise ValueError("项目配置无法稳定读取") from error
    return identity, _validate(workspace, yaml.loads(raw, string_keys=True))


def load_preferences(workspace):
    return _read(workspace)[1]


def select_framework(workspace, *, requested=None, current=None):
    for name in (requested, current):
        if name is not None:
            _validate(workspace, {"framework": name})
    if current is not None and requested is not None and current != requested:
        raise ValueError("先确认框架迁移方案并核实迁移结果")
    return current or requested or load_preferences(workspace).get("framework", "tospec")


def save_preferences(workspace, changes, *, confirmed=False):
    if confirmed is not True:
        raise PermissionError("保存项目偏好前须确认")
    before, data = _read(workspace)
    data.update(_validate(workspace, changes))
    content = yaml.dumps(data, sort_keys=True).encode()
    try:
        if before is None:
            _path(workspace).parent.mkdir(exist_ok=True)
            filesystem.create_exclusive(workspace, _CONFIG, content)
        else:
            filesystem.exchange(workspace, _CONFIG, before, content)
    except filesystem.Conflict as error:
        raise ValueError("项目配置已变化，停止保存") from error
