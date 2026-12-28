"""增量任务 6：Bootstrap 包选择、预览与知识库失败接续。"""
from __future__ import annotations

import json
import unittest

from task6_support import Task6BootstrapCase, write


class Task6BootstrapTests(Task6BootstrapCase):
    def test_help_lists_package_preview_and_legacy_options(self):
        result = self.run_bs("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for marker in ("--packages", "--packages-file", "--preview", "--agent-scope", "--components", "--workspace"):
            self.assertIn(marker, result.stdout + result.stderr)

    def test_both_reports_conflict_without_writes(self):
        target = self.project / "docs"
        target.write_text("protected")
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        result = self.run_bs("--components=both", "--preview", "--agents=codex",
                             "--packages=sample", "--doc-target", str(target))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("agent-install", result.stdout)
        self.assertIn("sample", result.stdout)
        self.assertIn("kb-install", result.stdout)
        self.assertIn("目标非空", result.stderr)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})

    def test_preview_does_not_write_target(self):
        self.publish()
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        result = self.run_bs("--components=both", "--preview", "--packages=sample", "--agents=codex", "--workspace", str(self.root), "--doc-target", str(self.project / "docs"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        self.assertEqual(after, before)

    def test_agent_failure_stops_before_docs(self):
        self.publish()
        result = self.run_bs("--components=both", "--agents=codex", "--packages=missing",
                             "--doc-target", str(self.project / "docs"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing", result.stderr)
        self.assertNotIn("kb-install", result.stdout + result.stderr)
        self.assertFalse((self.project / ".docsconfig").exists())

    def test_docs_requires_verified_environment(self):
        self.publish()
        (self.home / ".agents").mkdir()
        result = self.run_bs("--components=docs", "--doc-target", str(self.project / "docs"))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.project / ".docsconfig").exists())

    def test_project_preview_uses_selected_target_and_reports_unsupported_ide(self):
        options = ("--components=agent", "--preview", "--agent-scope=project",
                   "--packages=sample", "--doc-target", str(self.project / "docs"))
        result = self.run_bs(*options, "--agents=codex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.project.resolve()), result.stdout)
        mismatch = self.run_bs(*options, "--agents=cursor")
        self.assertNotEqual(mismatch.returncode, 0)
        self.assertIn("cursor", mismatch.stderr)
        self.assertFalse((self.project / ".agents").exists())

    def test_old_classification_maps_to_packages_in_preview(self):
        public = {"core/engineering/contracts", "core/writing", "core/foundation/scripts/lib"}
        for name in public:
            root = self.meta / "agent/modules" / name
            write(root / "run", "hello")
            write(root / "manifest.yaml", json.dumps(dict(
                schema=2, kind="module", name=name, version="2026.1228.1", contract="1.0.0",
                exports={"api": "run"}, distribution={"include": ["run"]})))
        result = self.run_bs("--components=agent", "--preview", "--agents=codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        plan = json.loads(result.stdout.splitlines()[1])
        self.assertEqual({row["name"] for row in plan["lock"]["roots"]}, public | {"sample"})
        self.assertTrue(plan["regression"])
        self.assertFalse((self.home / ".agents").exists())


if __name__ == "__main__":
    unittest.main()
