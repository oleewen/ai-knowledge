"""task6 bootstrap 回归共用夹具。"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from support import bash5 as _shared_bash5

ROOT = Path(__file__).resolve().parents[3]
BOOTSTRAP = ROOT / "bootstrap.sh"


def bash5():
    return _shared_bash5()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class Task6BootstrapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task6-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.project = self.root / "project"
        write(self.project / "README.md", "# Project\n")

    def run_bs(self, *args, env=None):
        env2 = dict(os.environ, HOME=str(self.home), GIT_REPO_URL=str(ROOT), GIT_REF="HEAD", PATH="/opt/homebrew/bin:/usr/bin:" + os.environ.get("PATH", ""))
        if env:
            env2.update(env)
        argv = list(args)
        if "--meta" not in argv and not any(item.startswith("--meta=") for item in argv):
            argv.extend(["--meta", str(ROOT)])
        return subprocess.run([bash5(), str(BOOTSTRAP), *argv], capture_output=True, text=True, env=env2)
