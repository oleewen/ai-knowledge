"""增量任务 6：Bootstrap 包选择、预览与知识库失败接续。"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BOOTSTRAP = ROOT / "bootstrap.sh"


def bash5():
    for p in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash") or ""):
        if p and Path(p).is_file() and subprocess.run([p, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True).returncode == 0:
            return p
    raise AssertionError("缺少 Bash 5+")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class Task6BootstrapTests(unittest.TestCase):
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
        return subprocess.run([bash5(), str(BOOTSTRAP), *args], capture_output=True, text=True, env=env2)

    def test_help_lists_package_preview_and_legacy_options(self):
        result = self.run_bs("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for marker in ("--packages", "--packages-file", "--preview", "--agent-scope", "--components", "--workspace"):
            self.assertIn(marker, result.stdout + result.stderr)

    def test_preview_does_not_write_target(self):
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        result = self.run_bs("--components=both", "--preview", "--agents=codex", "--workspace", str(self.root), "--doc-target", str(self.project / "docs"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        self.assertEqual(after, before)

    def test_agent_success_and_docs_failure_preserves_agent_and_retry_continues(self):
        # Invalid doc target parent makes docs-install fail after agent-install succeeds.
        bad_doc = self.project / "docs"
        parent = self.project
        # Make docs-install fail after agent-install by making the docs target a file.
        # Doc target parent exists, so bootstrap reaches docs-install; docs-install rejects the path.
        (self.project / "docs").parent.mkdir(parents=True, exist_ok=True)
        (self.project / "docs").write_text("not a directory\n", encoding="utf-8")

        result = self.run_bs(
            "--components=both", "--agents=codex", "--workspace", str(self.root),
            "--agent-scope=home", "--doc-target", str(bad_doc),
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("部分完成", result.stdout + result.stderr)
        self.assertTrue((self.home / ".agents/configs").is_file())
        self.assertTrue((self.home / ".codex").is_dir())
        # Retry docs phase with a valid target; existing agent tree is retained and docs completes.
        (self.project / "docs").unlink()
        # Clean leftover partial directory from failed docs-install before retry.
        import shutil as _sh
        if (self.project / "docs").is_dir():
            _sh.rmtree(self.project / "docs")
        # The failed docs attempt can leave a symlink target surface; retry uses a clean target.
        good_doc = self.project / "docs"
        # docs-install writes project/config agent link; project must be under the configured workspace.
        # move project under WORK_SPACE before retry while preserving the agent tree.
        if (good_doc / ".agents").exists() or (good_doc / ".agents").is_symlink():
            if (good_doc / ".agents").is_dir() and not (good_doc / ".agents").is_symlink():
                _sh.rmtree(good_doc / ".agents")
            else:
                (good_doc / ".agents").unlink()
        # Reuse the workspace/config created by the successful agent phase.
        # Retry docs after agent success; docs-install requires meta under WORK_SPACE,
        # so use bootstrap's normal both path with the retained agent tree.
        meta_copy = self.root / "meta"
        import shutil as _sh
        _sh.copytree(ROOT, meta_copy, ignore=_sh.ignore_patterns(".git", ".superpowers", "__pycache__", "*.pyc"), symlinks=True)
        if (meta_copy / "application/.agents").exists() or (meta_copy / "application/.agents").is_symlink():
            try:
                (meta_copy / "application/.agents").unlink()
            except PermissionError:
                pass
        subprocess.run(["git", "-C", str(meta_copy), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(meta_copy), "remote", "add", "origin", "https://example.invalid/meta.git"], check=True)
        result2 = self.run_bs(
            "--components=docs", "--meta", str(meta_copy), "--doc-target", str(good_doc),
            "--agent-scope=home", "--workspace", str(self.root),
        )
        self.assertEqual(result2.returncode, 0, result2.stdout + result2.stderr)
        self.assertTrue((good_doc / "knowledge-links.yaml").is_file())

    def test_old_classification_maps_to_packages_in_preview(self):
        # The preview must expose actual packages when old components are used.
        result = self.run_bs("--components=agent", "--preview", "--agents=codex", "--workspace", str(self.root))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout + result.stderr, r"packages|agent-install")


if __name__ == "__main__":
    unittest.main()
