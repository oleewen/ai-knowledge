"""增量任务 6：Bootstrap 包选择、预览与知识库失败接续。"""
from __future__ import annotations

import json
import subprocess
import unittest

import yaml

from task6_support import Task6BootstrapCase, write


class Task6BootstrapTests(Task6BootstrapCase):
    def setUp(self):
        super().setUp()
        subprocess.run(["git", "-C", self.project, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.project, "remote", "add", "origin",
                        "https://example.invalid/project.git"], check=True)

    def test_both_previews_public_init_and_reports_local_scope(self):
        target = self.project / "docs"
        result = self.run_bs("--components=both", "--agents=codex", "--preview", "--packages=sample",
                             "--doc-target", str(target), "--name", "交易", "--layer", "business")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("预览 kb-init", result.stdout)
        plan = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(plan["files"], ["knowledge.yaml", "README.md"])
        self.assertEqual((plan["name"], plan["layer"]), ("交易", "business"))
        self.assertIn("远端未核实", result.stdout)
        self.assertNotIn("kb-link", result.stdout)
        self.assertFalse(target.exists())

    def test_agent_is_the_default_even_with_a_project_target(self):
        target = self.project / "docs"
        write(target / "knowledge.yaml", "legacy data\n")
        result = self.run_bs("--agents=codex", "--packages=sample", "--preview",
                             "--doc-target", str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("agent-install", result.stdout)
        self.assertNotIn("kb-", result.stdout + result.stderr)
        self.assertEqual((target / "knowledge.yaml").read_text(), "legacy data\n")
        self.assertFalse((self.project / ".docsconfig").exists())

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
        self.assertIn("kb-init", result.stdout)
        self.assertIn("目标", result.stderr)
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
        self.assertNotIn("kb-init", result.stdout + result.stderr)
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

    def install_agent(self):
        from modules.platform.distribution.installation import source_install

        request = source_install.Install(self.home, meta=self.meta, packages=("sample",))
        request.apply(request.preview()["approval"], gate=lambda _: "isolated-round")

    def test_both_apply_reuses_public_init_without_implicit_link_or_migrate(self):
        self.publish()
        self.install_agent()
        target = self.project / "docs"
        result = self.run_bs("--components=docs", "--doc-target", str(target),
                             "--name", "交易", "--layer", "business")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("远端未核实", result.stdout)
        self.assertNotIn("kb-link", result.stdout + result.stderr)
        self.assertNotIn("kb-migrate", result.stdout + result.stderr)
        self.assertEqual({p.name for p in target.iterdir()}, {"knowledge.yaml", "README.md"})
        self.assertFalse((self.project / ".docsconfig").exists())
        self.assertFalse((target / "knowledge-links.yaml").exists())
        metadata = yaml.safe_load((target / "knowledge.yaml").read_bytes())
        self.assertTrue(metadata["id"].startswith("KB-"))
        self.assertEqual((metadata["name"], metadata["layer"], metadata["schemaVersion"]),
                         ("交易", "business", "1.0.0"))
        self.assertFalse({"parent", "children", "references"} & set(metadata))
        first_id = metadata["id"]
        stamps = {p: p.stat().st_mtime_ns for p in target.rglob("*")}
        preview = self.run_bs("--components=both", "--agents=codex", "--packages=sample",
                              "--preview", "--doc-target", str(target),
                              "--name", "交易", "--layer", "business")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        plan = json.loads(preview.stdout.splitlines()[-1])
        self.assertEqual(plan["files"], [])
        self.assertEqual(stamps, {p: p.stat().st_mtime_ns for p in target.rglob("*")})
        self.assertEqual(yaml.safe_load((target / "knowledge.yaml").read_bytes())["id"], first_id)

    def test_link_failure_preserves_initialization_and_retry_does_not_rewrite(self):
        self.publish()
        self.install_agent()
        target = self.project / "docs"
        missing = self.project / "missing-parent"
        first = self.run_bs("--components=docs", "--doc-target", str(target),
                            "--name", "交易", "--layer", "business",
                            "--link-parent", str(missing))
        self.assertNotEqual(first.returncode, 0)
        self.assertIn("建联失败", first.stderr)
        self.assertIn("已保留", first.stderr)
        self.assertEqual({p.name for p in target.iterdir()}, {"knowledge.yaml", "README.md"})
        metadata = yaml.safe_load((target / "knowledge.yaml").read_bytes())
        self.assertFalse({"parent", "children", "references"} & set(metadata))
        stamps = {p: p.stat().st_mtime_ns for p in target.rglob("*")}
        retry = self.run_bs("--components=docs", "--doc-target", str(target),
                            "--name", "交易", "--layer", "business",
                            "--link-parent", str(missing))
        self.assertNotEqual(retry.returncode, 0)
        self.assertIn("建联失败", retry.stderr)
        self.assertEqual(stamps, {p: p.stat().st_mtime_ns for p in target.rglob("*")})
        self.assertEqual(yaml.safe_load((target / "knowledge.yaml").read_bytes())["id"],
                         metadata["id"])


if __name__ == "__main__":
    unittest.main()
