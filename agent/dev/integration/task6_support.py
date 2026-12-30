"""task6 bootstrap 回归共用夹具。"""
from __future__ import annotations

import json
import os
import sys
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


def sample_skill(meta):
    skill = meta / "agent/skills/sample"
    write(skill / "SKILL.md", "---\nname: sample\n---\nhello")
    write(skill / "manifest.yaml", json.dumps(dict(
        schema=2, kind="skill", name="sample", version="2026.1228.1",
        contract="1.0.0", exports={"entry": "SKILL.md"},
        distribution={"include": ["manifest.yaml", "SKILL.md"]})))


class Task6BootstrapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task6-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.project = self.root / "project"
        write(self.project / "README.md", "# Project\n")

        self.home.mkdir()
        self.meta = self.root / "meta"
        sample_skill(self.meta)

    def publish(self):
        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(self.meta), "-c", "user.name=test",
                 "-c", "user.email=test@example.invalid", *args], text=True).strip()

        git("init", "-q", "-b", "main")
        for serial in (1, 2):
            version = f"2026.1228.{serial}"
            for layer in ("application", "business", "enterprise", "system"):
                write(self.meta / layer / "DESIGN.md", f"version: {version}\n")
            git("add", ".")
            extra = ["-m", "KB-Cutover: 1"] if serial == 1 else []
            git("commit", "-qm", f"docs-publish: version {version}", *extra)
        return git("rev-parse", "HEAD")

    def run_bs(self, *args, env=None):
        env2 = dict(os.environ, AGENT_INSTALL_PYTHON=sys.executable,
                    KNOWLEDGE_PYTHON=sys.executable, HOME=str(self.home),
                    GIT_REPO_URL=str(ROOT), GIT_REF="HEAD",
                    PATH="/opt/homebrew/bin:/usr/bin:" + os.environ.get("PATH", ""))
        if env:
            env2.update(env)
        argv = list(args)
        if "--meta" not in argv and not any(item.startswith("--meta=") for item in argv):
            argv.extend(["--meta", str(self.meta)])
        return subprocess.run([bash5(), str(BOOTSTRAP), *argv], capture_output=True, text=True, env=env2)
