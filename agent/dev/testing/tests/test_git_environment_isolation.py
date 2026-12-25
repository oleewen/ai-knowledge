"""Regression tests for isolation of Git-related environment in test subprocesses."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class GitEnvironmentIsolationTests(unittest.TestCase):
    def test_suite_subprocess_does_not_inherit_parent_git_repository(self):
        root = Path(tempfile.mkdtemp(prefix="git-env-isolation-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        package = root / "agent/modules/demo"
        tests = package / "tests"
        tests.mkdir(parents=True)
        (package / "manifest.yaml").write_text("kind: module\nname: demo\n", encoding="utf-8")
        (tests / "test_probe.py").write_text(
            "import os, unittest\n"
            "class ProbeTests(unittest.TestCase):\n"
            "    def test_no_git_repository_env(self):\n"
            "        self.assertEqual(os.environ.get('GIT_DIR'), None)\n"
            "        self.assertEqual(os.environ.get('GIT_WORK_TREE'), None)\n",
            encoding="utf-8",
        )
        discovery = Path(__file__).resolve().parents[1] / "discovery.py"
        env = dict(os.environ)
        env.update(
            GIT_DIR="/tmp/some-other-repository/.git",
            GIT_WORK_TREE="/tmp/some-other-repository",
        )
        result = subprocess.run(
            [sys.executable, "-B", str(discovery), str(root), "--suite", "module:demo:demo"],
            env=env, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
