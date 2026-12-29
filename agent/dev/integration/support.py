"""共享集成测试支持：Bash 5、Python 和保留软链的夹具复制。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def _candidates(env_name: str, fallbacks: tuple[str, ...]) -> list[str]:
    values = [os.environ.get(env_name, ""), *fallbacks, shutil.which("bash") or ""]
    return [value for value in values if value]


def bash5() -> str:
    candidates = _candidates("BASH5", ("/opt/homebrew/bin/bash", "/usr/local/bin/bash"))
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if not path or not os.access(path, os.X_OK):
            continue
        probe = subprocess.run([path, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True)
        if probe.returncode == 0:
            return path
    raise AssertionError("需要 Bash 5+")


def python() -> str:
    candidates = [os.environ.get("KNOWLEDGE_PYTHON", ""), os.environ.get("TEST_PYTHON", ""), "/opt/homebrew/bin/python3.12", "/opt/homebrew/bin/python3.13", "/usr/bin/python3", shutil.which("python3") or ""]
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if not path or not os.access(path, os.X_OK):
            continue
        probe = subprocess.run([path, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"], capture_output=True)
        if probe.returncode == 0:
            return path
    raise AssertionError("需要 Python 3.10+")


def copy_meta_tree(source: str | Path, destination: str | Path) -> None:
    """复制元库时保留相对软链，避免把应用/.agents 物化成真实目录。"""
    def ignore(directory, names):
        return {name for name in names
                if name == "__pycache__" or name.endswith(".pyc")
                or (name.startswith(".") and name not in {".docsconfig", ".gitignore", ".gitattributes", ".github"})}

    shutil.copytree(source, destination, symlinks=True, ignore=ignore)


def isolated_install(repo, home, packages=None, *, runtime=None):
    """在独立解释器使用指定副本的安装 API。仅替代会递归运行本套件的回归门禁。"""
    probe = """
import sys
from pathlib import Path
repo, home = map(Path, sys.argv[1:3])
sys.path.insert(0, sys.argv[3])
from modules.platform.distribution.installation import Install
request = Install(home, meta=repo, packages=tuple(sys.argv[4:]))
plan = request.preview()
request.apply(plan['approval'], gate=lambda source: source == repo)
"""
    names = packages.split(",") if packages else []
    if home.resolve() == Path.home().resolve():
        raise ValueError("拒绝实装")
    return subprocess.run(
        [sys.executable, "-IB", "-c", probe, repo.resolve(), home.resolve(),
         runtime or repo.resolve() / "agent", *names],
        cwd=home, env=dict(os.environ, HOME=str(home.parent), PIP_NO_INDEX="1", PYTHONPATH=""),
        capture_output=True, text=True,
    )


def install_entry(meta, home, *args, stop=None):
    """运行真实 apply 参数解析、批准校验与写入。替代递归门禁并注入事务检查点。"""
    probe = """
import runpy, sys
from pathlib import Path
from unittest.mock import patch
stop, entry = sys.argv[1:3]
sys.argv = sys.argv[2:]
sys.path.insert(0, str(Path(entry).parents[3]))
from dev.testing.regression import Gate
from modules.platform.distribution.installation import managed
apply = managed.apply
def checkpoint(path):
    if path == stop:
        raise OSError('injected ' + path)
def checked(*args):
    return apply(*args, checkpoint=checkpoint)
with patch.object(Gate, 'ensure', return_value={'ready': True}), patch.object(Gate, 'recheck'), \
        patch.object(managed, 'apply', checked):
    runpy.run_path(entry, run_name='__main__')
"""
    if home.resolve() == Path.home().resolve():
        raise ValueError("拒绝实装")
    script = Path(__file__).resolve().parents[2] / "skills/agent-install/scripts/install.py"
    return subprocess.run([sys.executable, "-IB", "-c", probe, stop or "", script,
                           *args, "--meta", meta, "--home", home],
                          cwd=home, capture_output=True, text=True)
