import os
import tempfile
import unittest
from pathlib import Path

from agent.dev.testing.native_guard import NativeGuard, GuardError


class NativeGuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skills = self.root / "skills"
        for name in "grilling to-spec to-tickets implement-spec implement tdd code-review".split():
            skill = self.skills / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(name)
        self.entry = self.skills / "tdd/SKILL.md"

    def test_snapshot_detects_external_edit_without_restoring(self):
        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        guard.verify(before)
        self.entry.write_text("external")
        with self.assertRaisesRegex(GuardError, "SKILL.md"):
            guard.verify(before)
        self.assertEqual(self.entry.read_text(), "external")

    def test_preflight_rejects_aliases_copies_and_install_overwrite(self):
        copy = self.root / "copy"
        copy.mkdir()
        (copy / "SKILL.md").write_text("copy")
        alias = self.root / "alias"
        alias.symlink_to(self.entry.parent)
        hard = self.root / "hard"
        os.link(self.entry, hard)
        external = self.root / "external"
        external.mkdir()
        (copy / "scripts").symlink_to(external)
        guard = NativeGuard(self.skills, copy)
        before = guard.snapshot()
        safe = self.root / "output"
        guard.preflight(before, writes=[safe], installs=[(safe, self.skills / "other")])
        for path in (alias / "new", hard, copy, external / "new", self.skills, self.entry):
            with self.subTest(path=path), self.assertRaises(GuardError):
                guard.preflight(before, writes=[safe, path])
        for pair in ((safe, alias), (hard, safe), (safe, self.root / "new/tdd")):
            with self.subTest(pair=pair), self.assertRaises(GuardError):
                guard.preflight(before, installs=[pair])
        self.assertFalse(safe.exists())
        self.entry.rename(self.root / "missing")
        with self.assertRaises(GuardError):
            guard.preflight(before, writes=[safe])

    def test_link_cycle_stops_snapshot(self):
        (self.skills / "tdd/loop").symlink_to("loop")
        with self.assertRaises(GuardError):
            NativeGuard(self.skills).snapshot()

    def test_metadata_only_drift_blocks_next_write(self):
        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        self.entry.chmod(0o700)
        with self.assertRaises(GuardError):
            guard.preflight(before, writes=[self.root / "safe"])
        before = guard.snapshot()
        os.utime(self.entry, (1, 1))
        with self.assertRaises(GuardError):
            guard.verify(before)
