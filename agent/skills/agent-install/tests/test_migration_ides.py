"""Filesystem contracts for migrating legacy IDE links."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import migration_plan
import migration_ides as ides


class IdeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.store = self.home / ".agents"
        self.agent = self.home / "repo/agent"
        self.old = self.store / "rules/coding/java-guidelines.md"
        self.new = self.store / migration_plan.HISTORY[self.old.relative_to(self.store).as_posix()][0]
        self.source = self.agent / self.new.relative_to(self.store)
        data = (SCRIPTS.parents[2] / self.new.relative_to(self.store)).read_bytes()
        for path in self.old, self.new, self.source:
            path.parent.mkdir(parents=True)
            path.write_bytes(data)
        key = 2166136261
        for byte in os.fsencode(self.agent / "rules"):
            key = ((key ^ byte) * 16777619) & 0xffffffff
        manifest = self.store / f".agent-install/manifests/rules/{key:08x}.manifest"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("# agent-install manifest v1\ncoding\n")

    def link(self, ide="codex", name="rules/coding"):
        path = self.home / ("." + ide) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(os.path.relpath(self.store / name, path.parent))
        return path

    def preview(self, **kwargs):
        plan = migration_plan.build_plan(self.store, self.agent, home=self.home, **kwargs)
        return json.loads(json.dumps(ides.preview(plan, self.store, self.home)))

    def test_whole_and_entry_links_across_six_ides(self):
        links = [self.link(ide, "rules" if ide == "cursor" else "rules/coding")
                 for ide in ("codex", "cursor", "claude", "kiro", "trae", "workbuddy")]
        result = self.preview()
        self.assertCountEqual(list(map(str, links)), result["migrated"])
        self.assertTrue(all(link.is_symlink() for link in links))
        ides.apply(result)
        for link in links:
            self.assertFalse(os.path.lexists(link))
            root = self.home / link.relative_to(self.home).parts[0]
            self.assertTrue((root / "modules").samefile(self.store / "modules"))
            self.assertFalse((root / "skills").exists())
        self.assertTrue(self.old.exists())
        self.assertEqual([], self.preview()["actions"])

    def test_private_mixed_unmanaged_and_broken_links_stay(self):
        mixed = self.link()
        private = self.old.with_name("private")
        private.write_text("mine")
        broken = self.link("cursor", "scripts/unknown")
        foreign = self.home / ".trae/rules"
        foreign.parent.mkdir()
        foreign.symlink_to(self.agent)
        untouched = self.home / ".kiro"
        untouched.mkdir()
        result = self.preview()
        self.assertEqual([], result["migrated"])
        self.assertIn(str(mixed), result["keep"])
        self.assertIn(str(broken), result["keep"])
        ides.apply(result)
        self.assertTrue(all(p.is_symlink() for p in (mixed, broken, foreign)))
        self.assertEqual([], list(untouched.iterdir()))
        self.assertEqual("mine", private.read_text())

    def test_modules_conflicts_and_existing_install_links(self):
        blocked = self.link()
        directory = self.home / ".codex/modules"
        directory.mkdir()
        other = self.link("trae")
        foreign = self.home / ".trae/modules"
        foreign.symlink_to(self.agent)
        ready = self.link("claude")
        existing = self.link("claude", "modules")
        pending = self.link("cursor")
        result = self.preview()
        self.assertCountEqual([str(ready), str(pending)], result["migrated"])
        installed = self.link("cursor", "modules")
        ides.apply(result)
        self.assertTrue(blocked.is_symlink() and other.is_symlink())
        self.assertTrue(directory.is_dir() and foreign.samefile(self.agent))
        self.assertFalse(ready.is_symlink() or pending.is_symlink())
        ides.rollback(result)
        self.assertTrue(existing.is_symlink() and installed.is_symlink())
        self.assertTrue(ready.is_symlink() and pending.is_symlink())

    def test_planned_target_must_be_installed_and_match_before_switch(self):
        link = self.link()
        self.new.unlink()
        planned = {str(self.new.relative_to(self.store)): self.source}
        result = self.preview(planned=planned)
        self.assertEqual([str(link)], result["migrated"])
        for data in (None, b"wrong"):
            if data:
                self.new.write_bytes(data)
            with self.assertRaisesRegex(RuntimeError, "java-guidelines"):
                ides.apply(result)
            self.assertTrue(link.is_symlink())
            self.assertFalse(os.path.lexists(self.home / ".codex/modules"))
        self.new.write_bytes(self.source.read_bytes())
        ides.apply(result)
        self.assertFalse(link.is_symlink())

    def test_drift_during_switch_restores_only_our_writes(self):
        first = self.link()
        second = self.link("claude")
        modules = self.home / ".codex/modules"
        result = self.preview()
        unlink = os.unlink

        def edit_after_first(path, *args, **kwargs):
            unlink(path, *args, **kwargs)
            if Path(path) == first:
                unlink(second)
                second.symlink_to(self.agent)
                unlink(modules)
                modules.symlink_to(self.agent)

        with patch("os.unlink", edit_after_first):
            with self.assertRaisesRegex(RuntimeError, "claude"):
                ides.apply(result)
        self.assertEqual("../../.agents/rules/coding", os.readlink(first))
        self.assertTrue(second.samefile(self.agent) and modules.samefile(self.agent))
        self.assertIn(str(modules), result["conflicts"])
        self.assertFalse(os.path.lexists(self.home / ".claude/modules"))

    def test_rollback_does_not_write_through_replaced_parent(self):
        link = self.link()
        result = self.preview()
        ides.apply(result)
        link.parent.rename(link.parent.with_name("saved"))
        link.parent.symlink_to(self.agent)
        self.assertIn(str(link), ides.rollback(result))
        self.assertFalse(os.path.lexists(self.agent / "coding"))
        self.assertFalse(os.path.lexists(self.home / ".codex/modules"))

    def test_unwritable_second_ide_undoes_first(self):
        first = self.link()
        second = self.link("claude")
        result = self.preview()
        second.parent.chmod(0o555)
        try:
            with self.assertRaises(PermissionError):
                ides.apply(result)
        finally:
            second.parent.chmod(0o755)
        for link in first, second:
            self.assertTrue(link.is_symlink())
            self.assertFalse(os.path.lexists(link.parents[1] / "modules"))

    def test_private_empty_directory_also_keeps_whole_link(self):
        link = self.link(name="rules")
        (self.old.parent / "mine").mkdir()
        result = self.preview()
        self.assertIn(str(link), result["keep"])
        self.assertFalse(result["actions"])

    def test_lexically_matching_broken_link_is_not_proof(self):
        link = self.home / ".codex/rules"
        link.parent.mkdir()
        link.symlink_to("../missing/../.agents/rules")
        result = self.preview()
        self.assertFalse(result["migrated"])
        self.assertIn(str(link), result["keep"])

    def test_existing_module_link_must_still_resolve_at_cutover(self):
        link = self.link()
        root = self.home / ".codex"
        bridge = root / "bridge"
        bridge.mkdir()
        (root / "modules").symlink_to("bridge/../../.agents/modules")
        result = self.preview()
        self.assertEqual([str(link)], result["migrated"])
        bridge.rename(root / "moved")
        with self.assertRaisesRegex(RuntimeError, "modules"):
            ides.apply(result)
        self.assertTrue(link.is_symlink())
