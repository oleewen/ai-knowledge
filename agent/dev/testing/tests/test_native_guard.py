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

    def test_intermediate_directory_link_and_ancestors_are_protected(self):
        folder = self.root / "outside/chain"
        folder.mkdir(parents=True)
        target = self.root / "target"
        target.mkdir()
        (target / "data").write_bytes(b"original")
        bridge = folder / "bridge"
        bridge.symlink_to(target)
        (self.entry.parent / "data").symlink_to(bridge / "data")
        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        for path in (bridge, folder, folder.parent):
            with self.subTest(path=path), self.assertRaises(GuardError):
                guard.preflight(before, writes=[path])
        bridge.rename(folder / "old")
        bridge.symlink_to(target)
        with self.assertRaises(GuardError):
            guard.verify(before)

    def test_batch_checks_all_destinations_before_writing_and_installs_only_files(self):
        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        output = self.root / "generated"
        source = self.root / "package"
        source.write_bytes(b"package")
        installed = self.root / "installed"
        alias = self.root / "alias"
        os.link(self.entry, alias)
        writes = [(output, b"written")]
        with self.assertRaises(GuardError):
            guard.execute(before, writes=writes, installs=[(source, installed), (source, alias)])
        self.assertFalse(output.exists())
        self.assertFalse(installed.exists())
        self.assertEqual(self.entry.read_bytes(), b"tdd")
        with self.assertRaises(TypeError):
            guard.execute(before, writes=writes, command="touch unexpected")
        self.assertFalse(output.exists())
        guard.execute(before, writes=writes, installs=[(source, installed)])
        self.assertEqual(output.read_bytes(), b"written")
        self.assertEqual(installed.read_bytes(), b"package")

    def test_failed_write_still_reports_external_drift_and_preserves_failure(self):
        from unittest.mock import patch

        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        output = self.root / "output"

        def fail(path, data):
            self.entry.write_text("external")
            raise OSError("disk full")

        with patch.object(Path, "write_bytes", fail):
            with self.assertRaisesRegex(GuardError, "SKILL.md") as raised:
                guard.execute(before, writes=[(output, b"x")])
        self.assertIsInstance(raised.exception.__context__, OSError)
        self.assertEqual(self.entry.read_text(), "external")

    def test_exact_native_content_blocks_entire_write_or_install_batch(self):
        guard = NativeGuard(self.skills)
        reference = self.entry.parent / "guide.md"
        reference.write_bytes(b"native reference")
        package = self.root / "package"
        package.write_bytes(reference.read_bytes())
        before = guard.snapshot()
        first = self.root / "first"
        renamed = self.root / "renamed"
        for plan in (
            dict(writes=[(first, b"safe"), (renamed, self.entry.read_bytes())]),
            dict(writes=[(first, b"safe")], installs=[(package, renamed)]),
        ):
            with self.subTest(plan=plan):
                with self.assertRaises(GuardError):
                    guard.execute(before, **plan)
                self.assertFalse(first.exists())
                self.assertFalse(renamed.exists())

    def test_wrapped_originals_and_licenses_block_whole_batch_but_empty_is_allowed(self):
        (self.entry.parent / "empty").write_bytes(b"")
        (self.entry.parent / "LICENSE.md").write_bytes(b"shared license")
        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        original = self.entry.read_bytes()
        package = self.root / "package"
        package.write_bytes(b"prefix" + original + b"suffix")
        first = self.root / "first"
        dst = self.root / "renamed"
        for plan in (
            dict(writes=[(first, b"safe"), (dst, original + b"\n")]),
            dict(writes=[(first, b"safe"), (dst, b"shared license")]),
            dict(writes=[(first, b"safe")], installs=[(package, dst)]),
        ):
            with self.subTest(plan=plan):
                with self.assertRaises(GuardError):
                    guard.execute(before, **plan)
                self.assertFalse(first.exists())
                self.assertFalse(dst.exists())
        guard.execute(before, writes=[(dst, b"")])
        self.assertEqual(dst.read_bytes(), b"")

    def test_declared_native_source_blocks_rewritten_output_even_via_alias(self):
        alias = self.root / "alias"
        os.link(self.entry, alias)
        guard = NativeGuard(self.skills)
        before = guard.snapshot()
        dst = self.root / "derived"
        renamed = self.root / "renamed"
        renamed.write_bytes(self.entry.read_bytes())
        for source in (self.entry, alias, renamed):
            with self.subTest(source=source), self.assertRaises(GuardError):
                guard.execute(before, sources=[source], writes=[(dst, b"rewritten")])
            self.assertFalse(dst.exists())
        safe = self.root / "independent"
        safe.write_bytes(b"input")
        guard.execute(before, sources=[safe], writes=[(dst, b"result")])
        self.assertEqual(dst.read_bytes(), b"result")
