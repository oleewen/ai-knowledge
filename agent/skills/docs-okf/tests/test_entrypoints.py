"""验证 docs-okf refresh/validate 入口，不创建已退役的目录产物。"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / "agent/skills/docs-okf/scripts"


class EntrypointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="docs-okf-entrypoints-")
        self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name).resolve()
        self.project = self.workspace / "project"
        self.project.mkdir()
        self.agent_home = self.workspace / "agent-home"
        (self.agent_home / ".agents").mkdir(parents=True)
        (self.agent_home / ".agents/configs").write_text(
            f"WORK_SPACE={self.workspace}\n", encoding="utf-8"
        )
        (self.project / ".docsconfig").write_text(
            f"REPO_DIR=project\nDOC_DIR=docs\nKNOWLEDGE_TYPE=company\n"
            f"AGENT_ROOT={self.agent_home}\nAGENT_DIR=.agents\n", encoding="utf-8"
        )
        self.default = self.make_bundle("docs")
        (self.default / ".agents").symlink_to(ROOT / "agent", target_is_directory=True)
        self.env = os.environ.copy()
        self.env.pop("BUNDLE", None)
        self.env.pop("DOCS_DIR", None)
        self.env.pop("DOCS_OKF_REPO_ABS", None)
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"
        self.bash = os.environ.get("BASH") or shutil.which("bash") or "/bin/bash"

    def make_bundle(self, name):
        bundle = self.project / name
        business = bundle / "knowledge/business"
        business.mkdir(parents=True)
        (bundle / "INDEX-GUIDE.md").write_text(
            "# INDEX-GUIDE\n## 四、领域模型\n<!-- docs-build:entity-index:begin -->\n"
            "### 视角入口\n<!-- docs-build:entity-index:end -->\n", encoding="utf-8"
        )
        (business / "VC-EXAMPLE").mkdir()
        (business / "VC-EXAMPLE/VC-EXAMPLE.md").write_text(
            "---\ntype: Value Chain\ntitle: 示例业务域\ndescription: 示例\n"
            'tags: [business, VC]\ntimestamp: "2026-06-16T00:00:00+08:00"\n'
            "id: VC-EXAMPLE\nperspective: business\nhierarchy: VC\nlayer_scope: company\n---\n"
            "<!-- markdownlint-disable-next-line MD025 -->\n# 示例业务域\n\n## 关系\n\n- (none)\n\n## 跨视角\n\n- (none)\n\n"
            "## 详细说明\n\n示例\n", encoding="utf-8"
        )
        return bundle

    def run_entry(self, script, *args, env=None):
        return subprocess.run(
            [self.bash, str(SCRIPTS / script), *args], cwd=self.project,
            env=env or self.env, text=True, capture_output=True
        )

    def snapshot(self):
        return {p.relative_to(self.project): p.read_bytes()
                for p in self.project.rglob("*") if p.is_file()}

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_no_artifacts(self, bundle):
        self.assertFalse((bundle / "index.md").exists())
        self.assertFalse((bundle / "viz.html").exists())

    def test_default_scope_is_doc_dir_knowledge(self):
        before = self.snapshot()
        result = self.run_entry("okf-refresh.sh", "--dry-run")
        self.assert_success(result)
        self.assertIn("KNOWLEDGE_DIR:  docs/knowledge", result.stdout)
        commands = [shlex.split(line[4:]) for line in result.stdout.splitlines()
                    if line.startswith(">>> ")]
        self.assertTrue(commands)
        for command in commands:
            self.assertIn("--knowledge", command)
            self.assertEqual(command[command.index("--knowledge") + 1], "docs/knowledge")
            self.assertNotIn("--docs-dir", command)
        self.assertEqual(before, self.snapshot())

    def test_old_docs_dir_option_is_rejected(self):
        result = self.run_entry("okf-validate.sh", "--docs-dir", "docs")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--docs-dir", result.stderr)

    def test_refresh_cli_nested_knowledge_runs_without_artifacts(self):
        target = self.make_bundle("nested/alternate bundle")
        knowledge = target / "knowledge"
        result = self.run_entry("okf-refresh.sh", "--knowledge", "nested/alternate bundle/knowledge/")
        self.assert_success(result)
        self.assert_no_artifacts(knowledge)
        self.assertFalse((self.project / "alternate bundle").exists())
        self.assert_success(self.run_entry("okf-validate.sh", "--knowledge", "nested/alternate bundle/knowledge"))

    def test_refresh_rejects_absolute_knowledge(self):
        target = self.make_bundle("nested/absolute")
        before = self.snapshot()
        result = self.run_entry("okf-refresh.sh", f"--knowledge={target}/")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(before, self.snapshot())

    def test_environment_overrides_are_ignored(self):
        target = self.make_bundle("nested/from-env")
        default_before = self.snapshot()
        env = dict(self.env, BUNDLE="nested/from-env/", DOCS_DIR="nested/from-env/")
        self.assert_success(self.run_entry("okf-refresh.sh", env=env))
        self.assert_no_artifacts(target)
        self.assert_no_artifacts(self.default)
        self.assertEqual(default_before, self.snapshot())

    def test_cli_knowledge_and_dry_run_has_no_writes(self):
        self.make_bundle("nested/preview bundle")
        before = self.snapshot()
        result = self.run_entry(
            "okf-refresh.sh", "--knowledge=nested/preview bundle/knowledge", "--dry-run",
        )
        self.assert_success(result)
        commands = [shlex.split(line[4:]) for line in result.stdout.splitlines()
                    if line.startswith(">>> ")]
        self.assertTrue(commands)
        for command in commands:
            self.assertEqual(command[command.index("--knowledge") + 1], "nested/preview bundle/knowledge")
        joined = [" ".join(command) for command in commands]
        self.assertFalse(any("generate_index.py" in command for command in joined))
        self.assertFalse(any("visualize.py" in command for command in joined))
        self.assertFalse(any("validate_viz_index.py" in command for command in joined))
        self.assertTrue(any("inject_frontmatter.py" in command for command in joined))
        self.assertTrue(any("okf-validate.sh" in command for command in joined))
        self.assertEqual(before, self.snapshot())

    def test_empty_bundle_rejected_without_writes(self):
        before = self.snapshot()
        for script in ("okf-refresh.sh", "okf-validate.sh"):
            for args in (("--knowledge=",), ("--knowledge", ""), ("--knowledge",), ("--knowledge", "--dry-run")):
                with self.subTest(script=script, args=args):
                    result = self.run_entry(script, *args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(before, self.snapshot())

    def test_refresh_does_not_create_artifacts_and_validate_is_read_only(self):
        self.assert_success(self.run_entry("okf-refresh.sh"))
        self.assert_no_artifacts(self.default)
        before = self.snapshot()
        self.assert_success(self.run_entry("okf-validate.sh"))
        self.assertEqual(before, self.snapshot())

    def test_validation_error_stops_remaining_refresh_steps(self):
        entity = self.default / "knowledge/business/VC-EXAMPLE/VC-EXAMPLE.md"
        entity.write_text("# 没有 frontmatter 的实体\n", encoding="utf-8")
        result = self.run_entry("okf-refresh.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("=== validate-viz-index ===", result.stdout)
        self.assertNotIn("okf-refresh 完成", result.stdout)

    def test_ordinary_knowledge_alias_still_refreshes_and_validates(self):
        target = self.make_bundle("ordinary/specs")
        alias = self.project / "ordinary-alias"
        alias.symlink_to(target, target_is_directory=True)
        knowledge = "ordinary-alias/knowledge"
        self.assert_success(self.run_entry("okf-refresh.sh", "--knowledge", knowledge))
        self.assert_success(self.run_entry("okf-validate.sh", "--knowledge", knowledge))
        self.assert_no_artifacts(target / "knowledge")

    def test_validation_ignores_governance_profile_document(self):
        profile = self.default / "governance/profile.md"
        profile.parent.mkdir()
        profile.write_text(
            "# Profile\n\n不应被校验器特殊读取。\n", encoding="utf-8"
        )
        result = self.run_entry("okf-validate.sh")
        self.assert_success(result)
        combined = result.stdout + result.stderr
        self.assertNotIn("governance/profile.md", combined)
        self.assertNotIn("context.adoption", combined)

    def test_repo_alias_cannot_hide_session_knowledge(self):
        alias = self.project / "alias" / "superpowers/" "specs"
        alias.parent.mkdir(parents=True)
        alias.symlink_to(self.default, target_is_directory=True)
        before = self.snapshot()
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "validate_bundle.py"), "--repo", str(alias),
             "--knowledge", "."],
            cwd=self.project, env=self.env, text=True, capture_output=True,
        )
        self.assertEqual(before, self.snapshot(), result.stdout + result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("工作稿", result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
