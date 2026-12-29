"""增量任务 3：安装归属、平台发现入口与整批恢复。"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from modules.core.foundation.common.filesystem import transaction as tx
from modules.platform.distribution.installation import Install, managed
from support import install_entry
from test_task2_install_plan import manifest, snapshot, write


class Task3TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task3-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.module = self.root / "agent/modules/a"
        write(self.module / "manifest.yaml", manifest("a"))
        write(self.module / "src/a.txt", "old-a\n")
        self.request = Install(self.home, meta=self.root, packages=("a",))

    def prepare_upgrade(self):
        self.request.apply(self.request.preview()["approval"], gate=lambda _: True)
        write(self.module / "manifest.yaml", manifest("a", "2026.1217.1"))
        write(self.module / "src/a.txt", "new-a\n")
        return snapshot(self.home)

    def fail_at(self, stop, error):
        def interrupt(path):
            if path == stop:
                raise error

        with self.assertRaises(type(error)):
            managed.apply(self.home, self.request.source, self.request.preview()["approval"],
                          checkpoint=interrupt)

    def test_ownership_failure_restores_packages_lock_ownership_discovery_and_links(self):
        before = self.prepare_upgrade()
        self.fail_at(managed.STATE, OSError("ownership"))
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse(tx.pending(self.home))
        self.request.apply(self.request.preview()["approval"], gate=lambda _: True)
        self.assertEqual((self.home / ".codex/modules/a/src/a.txt").read_text(), "new-a\n")
        self.assertEqual(managed.read(self.home)["lock"]["packages"][0]["version"], "2026.1217.1")

    def test_forced_termination_leaves_backup_and_manual_restore_works(self):
        before = self.prepare_upgrade()
        self.fail_at(managed.STATE, KeyboardInterrupt())
        self.assertTrue(tx.pending(self.home))
        self.assertTrue(managed.recover(self.home))
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(managed.read(self.home)["lock"]["packages"][0]["version"], "2026.1216.1")

    def test_actual_install_entry_failure_injection_restores_all_state_and_retries(self):
        options = ("--packages", "a")
        preview = install_entry(self.root, self.home, "preview", *options)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        args = ("apply", *options, "--approve", json.loads(preview.stdout)["approval"])
        result = install_entry(self.root, self.home, *args, stop=managed.STATE)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("injected " + managed.STATE, result.stderr)
        self.assertEqual(snapshot(self.home), [])
        result = install_entry(self.root, self.home, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        state = managed.read(self.home)
        self.assertIn(".agents/modules/a/", state["files"])
        self.assertIn(".codex/modules", state["links"])
        modules = self.home / ".codex/modules"
        self.assertTrue(modules.is_symlink())
        self.assertEqual(modules.resolve(), self.home / ".agents/modules")
        self.assertEqual((modules / "a/src/a.txt").read_text(), "old-a\n")

    def test_source_upgrade_injection_restores_ownership_and_discovery(self):
        before = self.prepare_upgrade()
        for stop in (managed.LOCK, managed.STATE):
            with self.subTest(stop=stop):
                self.fail_at(stop, OSError(stop))
                self.assertEqual(snapshot(self.home), before)
                self.assertEqual(managed.read(self.home)["lock"]["packages"][0]["version"], "2026.1216.1")
