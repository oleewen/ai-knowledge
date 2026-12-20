"""增量任务 6：Bootstrap 包选择、预览与知识库失败接续。"""
from __future__ import annotations

import unittest

from task6_support import Task6BootstrapCase


class Task6BootstrapTests(Task6BootstrapCase):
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

    def test_old_classification_maps_to_packages_in_preview(self):
        # The preview must expose actual packages when old components are used.
        result = self.run_bs("--components=agent", "--preview", "--agents=codex", "--workspace", str(self.root))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout + result.stderr, r"packages|agent-install")


if __name__ == "__main__":
    unittest.main()
