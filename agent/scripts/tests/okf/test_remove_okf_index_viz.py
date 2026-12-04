"""Tests for the one-time OKF index/viz removal migration."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "agent/scripts/tools/remove_okf_index_viz.py"


class RemoveOkfIndexVizTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="remove-okf-index-viz-")
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name).resolve()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test User")

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(self.repo), *args],
            text=True,
            capture_output=True,
            check=check,
        )

    def write(self, relative: str, content: str = "# fixture\n") -> Path:
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def commit_all(self) -> None:
        self.git("add", ".")
        self.git("commit", "-q", "-m", "fixture")

    def run_script(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo), *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
        )

    def test_dry_run_is_default_and_does_not_delete(self):
        self.write("index.md")
        self.write("knowledge/index.md")
        self.write("viz.html")
        self.commit_all()

        result = self.run_script()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("dry-run", result.stdout)
        self.assertTrue((self.repo / "index.md").exists())
        self.assertTrue((self.repo / "knowledge/index.md").exists())
        self.assertTrue((self.repo / "viz.html").exists())

    def test_apply_deletes_only_clean_tracked_targets(self):
        self.write("index.md")
        self.write("knowledge/index.md")
        self.write("viz.html")
        self.commit_all()

        result = self.run_script("--apply")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.repo / "index.md").exists())
        self.assertFalse((self.repo / "knowledge/index.md").exists())
        self.assertFalse((self.repo / "viz.html").exists())

    def test_skips_dirty_tracked_and_untracked_targets(self):
        self.write("index.md", "old\n")
        self.write("viz.html", "<html>old</html>\n")
        self.commit_all()
        self.write("index.md", "dirty\n")
        self.write("nested/index.md", "untracked\n")

        result = self.run_script("--apply")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.repo / "index.md").exists())
        self.assertFalse((self.repo / "viz.html").exists())
        self.assertTrue((self.repo / "nested/index.md").exists())
        self.assertIn("skip", result.stdout.lower())
        self.assertIn("dirty", result.stdout.lower())
        self.assertIn("untracked", result.stdout.lower())

    def test_staged_target_is_skipped(self):
        self.write("index.md", "old\n")
        self.commit_all()
        self.write("index.md", "staged\n")
        self.git("add", "index.md")

        result = self.run_script("--apply")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.repo / "index.md").exists())
        self.assertIn("skip", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()
