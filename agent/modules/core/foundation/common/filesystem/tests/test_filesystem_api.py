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
