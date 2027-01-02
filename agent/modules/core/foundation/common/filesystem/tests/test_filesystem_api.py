import hashlib
import os
from pathlib import Path
import tempfile
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch
from modules.core.foundation.common import filesystem as fs


class SnapshotTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "file"
        self.file.write_bytes(b"old")
        self.base = fs.snapshot(self.root, "file")

    def test_identity_distinguishes_identical_replacement(self):
        first, data = fs.read_identity(self.root, "file")
        info = self.file.stat()
        self.assertEqual(data, b"old")
        self.assertEqual((first.device, first.inode), (info.st_dev, info.st_ino))
        self.assertEqual((first.mtime_ns, first.digest), self.base)
        other = self.root / "other"
        other.write_bytes(data)
        os.utime(other, ns=(0, first.mtime_ns))
        other.replace(self.file)
        self.assertEqual(fs.snapshot(self.root, "file"), self.base)
        second, _ = fs.read_identity(self.root, "file")
        self.assertNotEqual(first, second)

    def test_only_absent_leaf_is_missing(self):
        with self.assertRaises(FileNotFoundError):
            fs.read_identity(self.root, "missing")
        (self.root / "link").symlink_to(self.root.parent)
        (self.root / "broken").symlink_to("absent")
        os.mkfifo(self.root / "pipe")
        for name in ("missing/file", "link/file", "broken", "pipe"):
            with self.subTest(name=name), self.assertRaises(fs.Conflict):
                fs.read_identity(self.root, name)
        for name in ("../file", self.file):
            with self.assertRaises(ValueError):
                fs.read_identity(self.root, name)

    def test_directory_replaced_during_read(self):
        folder = self.root / "sub"
        folder.mkdir()
        self.file.rename(folder / "file")
        fstat = os.fstat

        def switch(fd):
            info = fstat(fd)
            if info.st_ino == (folder / "file").stat().st_ino:
                folder.rename(self.root / "old")
                folder.mkdir()
                (folder / "file").write_bytes(b"old")
            return info

        with patch.object(os, "fstat", switch), self.assertRaises(fs.Conflict):
            fs.read_identity(self.root, "sub/file")

    def test_change_after_initial_lookup(self):
        real_stat = os.stat
        for action in ("rewrite", "replace", "remove"):
            changed = False

            def mutate(path, **kwargs):
                nonlocal changed
                info = real_stat(path, **kwargs)
                if path == "file" and not changed:
                    changed = True
                    other = self.root / "other"
                    if action == "rewrite":
                        self.file.write_bytes(b"longer")
                    elif action == "replace":
                        other.write_bytes(self.file.read_bytes())
                        other.replace(self.file)
                    else:
                        self.file.rename(other)
                return info

            with self.subTest(action=action), patch.object(os, "stat", mutate):
                with self.assertRaises(fs.Conflict):
                    fs.read_identity(self.root, "file")

    def test_uncollected_inode_is_never_evidence(self):
        real_stat = os.stat
        real_fstat = os.fstat

        def incomplete(info):
            return os.stat_result((info.st_mode, None, *info[2:]))

        with patch.object(os, "stat", lambda *a, **kw: incomplete(real_stat(*a, **kw))), \
             patch.object(os, "fstat", lambda fd: incomplete(real_fstat(fd))), \
             self.assertRaises(fs.Conflict):
            fs.read_identity(self.root, "file")

    def test_open_file_replaced_with_identical_bytes(self):
        other = self.root / "other"
        other.write_bytes(b"old")
        os.utime(other, ns=(0, self.base.mtime_ns))
        original = self.file.stat()
        fstat = os.fstat

        def switch(fd):
            info = fstat(fd)
            if os.path.samestat(original, info) and other.exists():
                other.replace(self.file)
            return info

        with patch.object(os, "fstat", switch), self.assertRaises(fs.Conflict):
            fs.read_identity(self.root, "file")
        self.assertFalse(other.exists())

    def update(self):
        return fs.replace(self.root, "file", self.base, b"new")

    def test_conflict_each_field(self):
        os.utime(self.file, ns=(0, self.base.mtime_ns - 1000000000))
        with self.assertRaises(fs.Conflict):
            self.update()
        self.file.write_bytes(b"ext")
        os.utime(self.file, ns=(0, self.base.mtime_ns))
        with self.assertRaises(fs.Conflict):
            self.update()
        self.assertEqual(self.file.read_bytes(), b"ext")

    def test_backup_and_restore(self):
        fs.backup(self.root, "file", "saved")
        with self.assertRaises(FileExistsError):
            fs.backup(self.root, "file", "saved")
        new = self.update()
        self.assertEqual(new.digest, hashlib.sha256(b"new").hexdigest())
        self.assertEqual(new, fs.snapshot(self.root, "file"))
        fs.replace(self.root, "file", new, (self.root / "saved").read_bytes())
        self.assertEqual(self.file.read_bytes(), b"old")

    def test_failed_replace(self):
        with patch.object(os, "replace", side_effect=OSError("injected")):
            with self.assertRaises(OSError):
                self.update()
        self.assertEqual(list(self.root.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), b"old")
        self.update()

    def test_readback(self):
        real = os.replace
        def changed(*args, **kwargs):
            real(*args, **kwargs)
            self.file.write_bytes(b"later")
        with patch.object(os, "replace", changed):
            with self.assertRaises(fs.Unverified):
                self.update()
        self.assertEqual(self.file.read_bytes(), b"later")

    def test_contenders(self):
        def attempt(index):
            try:
                self.update()
                return True
            except fs.Conflict:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt, range(2))), 1)

    def test_boundary(self):
        (self.root / "link").symlink_to(self.file)
        (self.root / "dir").symlink_to(self.root.parent)
        for name in ["link", "dir/file", "../file", str(self.file)]:
            with self.subTest(name=name), self.assertRaises((OSError, ValueError)):
                fs.snapshot(self.root, name)
        self.file.unlink()
        with self.assertRaises(fs.Conflict):
            self.update()
