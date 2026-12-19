"""Read-only interpreter selection and non-interactive process calls."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def run(argv, *, cwd=None, env=None, timeout=30, check=False):
    if isinstance(argv, (str, bytes)) or not argv:
        raise ValueError("expected an argument vector")
    return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                          cwd=cwd, env=env, timeout=timeout, check=check)


def select(kind, candidates=None, *, project=None):
    if kind == "python":
        venv = Path(project or Path.cwd()) / ".venv"
        defaults = [os.getenv("KNOWLEDGE_PYTHON"), venv / "bin/python",
                    venv / "Scripts/python.exe", sys.executable, "python3", "python"]
        probe = ["-I", "-B", "-c", "import sys; sys.exit(sys.version_info < (3, 10))"]
    elif kind == "bash":
        defaults = [os.getenv("BASH5"), "/opt/homebrew/bin/bash", "/usr/local/bin/bash", "bash"]
        probe = ["--noprofile", "--norc", "-c", "((BASH_VERSINFO[0] >= 5))"]
    else:
        raise ValueError(kind)
    env = os.environ.copy()
    env.pop("BASH_ENV", None)
    for name in defaults if candidates is None else candidates:
        path = shutil.which(str(name)) if name else None
        if path:
            try:
                if run([path, *probe], env=env, timeout=5).returncode == 0:
                    return os.path.abspath(path)
            except (OSError, subprocess.TimeoutExpired):
                continue
    raise FileNotFoundError(f"no supported interpreter: {kind}")
