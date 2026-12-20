"""任务 02：技能入口切换的隔离迁移与恢复演练。

匿名夹具从旧布局（26 旧名）预览到目标组合（34 新名），注入失败后整批回退，
再核验锁、归属、用户配置与旧名无别名。迁移默认停用，测试不触碰真实 HOME。
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
MIGRATION = REPO / "agent" / "dev" / "migrations" / "skill-cutover"
REGISTRY = REPO / "agent" / "dev" / "migrations" / "registry.yaml"

import sys

if str(MIGRATION) not in sys.path:
    sys.path.insert(0, str(MIGRATION))

import migrate  # noqa: E402


class SkillCutoverMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="skill-cutover-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "home"
        self.fixture = migrate.load_fixture()
        self.before = migrate.build_anonymous_fixture(self.root, self.fixture)

    def test_registry_lists_migration_as_disabled(self):
        text = REGISTRY.read_text(encoding="utf-8")
        self.assertIn("id: skill-cutover", text)
        self.assertIn("status: disabled", text)

    def test_fixture_counts_match_design(self):
        self.assertEqual(self.fixture["counts"], {"legacy": 26, "retained": 8, "retired": 18, "new": 26, "current": 34})

    def test_preview_is_zero_write(self):
        before = migrate._snapshot(self.root)
        plan = migrate.preview(self.root, self.fixture)
        self.assertFalse(plan["writes"])
        self.assertEqual(plan["target_count"], 34)
        self.assertEqual(plan["retain"], sorted(self.fixture["retained"]))
        self.assertEqual(len(plan["remove"]), 18)
        self.assertEqual(len(plan["add"]), 26)
        self.assertEqual(migrate._snapshot(self.root), before)

    def test_apply_and_verify(self):
        plan = migrate.preview(self.root, self.fixture)
        result = migrate.execute(self.root, self.fixture, migrate.approval_digest(plan))
        self.assertTrue(result["writes"])
        self.assertEqual(migrate.verify(self.root, self.fixture), {"ok": True, "problems": [], "count": 34})
        for name in self.fixture["retired"]:
            self.assertFalse((self.root / "skills" / name).exists(), name)

    def test_injected_failures_restore_old_layout(self):
        plan = migrate.preview(self.root, self.fixture)
        digest = migrate.approval_digest(plan)
        for stage in ("remove", "add", "lock"):
            with self.subTest(stage=stage):
                migrate.build_anonymous_fixture(self.root, self.fixture) if False else None
                # rebuild fixture cleanly
                for child in self.root.iterdir():
                    import shutil
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                migrate.build_anonymous_fixture(self.root, self.fixture)
                before = migrate._snapshot(self.root)
                with self.assertRaises(migrate.MigrationError):
                    migrate.execute(self.root, self.fixture, digest, inject=stage)
                self.assertEqual(migrate._snapshot(self.root), before)

    def test_stale_approval_is_rejected(self):
        plan = migrate.preview(self.root, self.fixture)
        (self.root / "skills" / "agent-install" / "SKILL.md").write_text("tampered\n", encoding="utf-8")
        with self.assertRaises(migrate.MigrationError):
            migrate.execute(self.root, self.fixture, migrate.approval_digest(plan))

    def test_resume_after_completion_does_not_rewrite(self):
        plan = migrate.preview(self.root, self.fixture)
        digest = migrate.approval_digest(plan)
        checkpoint = Path(self.temp.name) / "checkpoint.json"
        first = migrate.execute(self.root, self.fixture, digest, checkpoint=checkpoint)
        self.assertTrue(first["writes"])
        second = migrate.execute(self.root, self.fixture, digest, checkpoint=checkpoint)
        self.assertTrue(second["resumed"])
        self.assertFalse(second["writes"])

    def test_restore_returns_old_lock_and_user_config(self):
        backup = Path(self.temp.name) / "backup"
        from modules.platform.distribution.installation import begin_transaction

        paths = [
            self.root / "skills",
            self.root / "manifest.lock",
            self.root / "-agent-install" / "ownership.json",
            self.root / "platform-discovery.json",
            self.root / ".docsconfig",
        ]
        begin_transaction(backup, paths)
        plan = migrate.preview(self.root, self.fixture)
        migrate.execute(self.root, self.fixture, migrate.approval_digest(plan))
        restored = migrate.restore(self.root, backup)
        self.assertTrue(restored["restored"])
        self.assertEqual(migrate._snapshot(self.root), self.before)
        self.assertIn("LIBRARY_ID=fixture-lib", (self.root / ".docsconfig").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
