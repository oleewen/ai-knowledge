"""增量任务 6：Agent 成功后知识库失败仍可接续。"""
from __future__ import annotations

import re
import subprocess
import unittest

from support import copy_meta_tree

from task6_support import ROOT, Task6BootstrapCase


class Task6BootstrapRetryTests(Task6BootstrapCase):
    def test_agent_success_and_docs_failure_preserves_agent_and_retry_continues(self):
        # Invalid doc target parent makes kb-install fail after agent-install succeeds.
        bad_doc = self.project / "docs"
        parent = self.project
        # Make kb-install fail after agent-install by making the docs target a file.
        # Doc target parent exists, so bootstrap reaches kb-install; kb-install rejects the path.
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
        # Clean leftover partial directory from failed kb-install before retry.
        import shutil as _sh
        if (self.project / "docs").is_dir():
            _sh.rmtree(self.project / "docs")
        # The failed docs attempt can leave a symlink target surface; retry uses a clean target.
        good_doc = self.project / "docs"
        # kb-install writes project/config agent link; project must be under the configured workspace.
        # move project under WORK_SPACE before retry while preserving the agent tree.
        if (good_doc / ".agents").exists() or (good_doc / ".agents").is_symlink():
            if (good_doc / ".agents").is_dir() and not (good_doc / ".agents").is_symlink():
                _sh.rmtree(good_doc / ".agents")
            else:
                (good_doc / ".agents").unlink()
        # Reuse the workspace/config created by the successful agent phase.
        # Retry docs after agent success; kb-install requires meta under WORK_SPACE,
        # so use bootstrap's normal both path with the retained agent tree.
        meta_copy = self.root / "meta"
        import shutil as _sh
        # 工作树的 .git 是指向原仓的文件，夹具只复制源码并独立初始化。
        copy_meta_tree(ROOT, meta_copy)
        if (meta_copy / "application/.agents").exists() or (meta_copy / "application/.agents").is_symlink():
            try:
                (meta_copy / "application/.agents").unlink()
            except PermissionError:
                pass
        subprocess.run(["git", "-C", str(meta_copy), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(meta_copy), "remote", "add", "origin", "https://example.invalid/meta.git"], check=True)
        for layer in ("application", "business", "enterprise", "system"):
            design = meta_copy / layer / "DESIGN.md"
            design.write_text(re.sub(r"(?m)^version:.*$", "version: 2026.1228.1", design.read_text()))
        subprocess.run(["git", "-C", str(meta_copy), "add", "application", "business", "enterprise", "system"], check=True)
        subprocess.run(["git", "-C", str(meta_copy), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "docs-publish: version 2026.1228.1", "-m", "KB-Cutover: 1"], check=True)
        result2 = self.run_bs(
            "--components=docs", "--meta", str(meta_copy), "--doc-target", str(good_doc),
            "--agent-scope=home", "--workspace", str(self.root),
        )
        self.assertEqual(result2.returncode, 0, result2.stdout + result2.stderr)
        self.assertTrue((good_doc / "knowledge-links.yaml").is_file())



if __name__ == "__main__":
    unittest.main()
