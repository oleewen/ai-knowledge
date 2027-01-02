import ctypes
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

from modules.core.foundation.common import filesystem as fs
from modules.core.foundation.common.filesystem import transaction


class PublishTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "file"

    def test_one_creator(self):
        start = Barrier(2)

        def create(data):
            start.wait()
            try:
                return fs.create_exclusive(self.root, "file", data), data
            except (BlockingIOError, FileExistsError):
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = list(filter(None, pool.map(create, [b"a", b"b"])))
        self.assertEqual(winners, [fs.read_identity(self.root, "file")])
        with self.assertRaises(FileExistsError):
            fs.create_exclusive(self.root, "file", b"other")
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_reuse_and_contention(self):
        pool = ThreadPoolExecutor(2)
        self.addCleanup(pool.shutdown)
        with fs.directory_lock(self.root) as lock:
            with self.assertRaises(BlockingIOError):
                fs.create_exclusive(self.root, "file", b"x")
            fs.create_exclusive(self.root, "file", b"old", lock=lock)
            base = fs.snapshot(self.root, "file")
            write = pool.submit(fs.replace, self.root, "file", base, b"new")
            batch = pool.submit(transaction.commit, self.root, {}, {})
            for future in (write, batch):
                with self.assertRaises(TimeoutError):
                    future.result(timeout=0.05)
        write.result()
        batch.result()
        with self.assertRaises(fs.Conflict):
            fs.create_exclusive(self.root, "second", b"x", lock=lock)

    def original(self):
        self.path.write_bytes(b"old")
        self.path.chmod(0o640)
        return fs.read_identity(self.root, "file")[0]

    def test_exchange_requires_current_identity(self):
        old = self.original()
        with fs.directory_lock(self.root) as lock:
            with self.assertRaises(BlockingIOError):
                fs.exchange(self.root, "file", old, b"new")
            new = fs.exchange(self.root, "file", old, b"new", lock=lock)
        with self.assertRaises(fs.Conflict):
            fs.exchange(self.root, "file", old, b"stale")
        self.assertEqual(fs.read_identity(self.root, "file"), (new, b"new"))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def during_move(self, before, after=lambda: None):
        libc = ctypes.CDLL(None, use_errno=True)

        def wrap(move):
            def run(*args):
                before()
                result = move(*args)
                after()
                return result
            return run

        for symbol in ("renameat2", "renameatx_np"):
            if hasattr(libc, symbol):
                setattr(libc, symbol, wrap(getattr(libc, symbol)))
        return patch.object(ctypes, "CDLL", return_value=libc)

    def test_changed_original_is_restored(self):
        old = self.original()
        def change():
            if self.path.read_bytes() == b"old":
                self.path.write_bytes(b"foreign")

        with self.during_move(change), self.assertRaises(fs.Restored) as caught:
            fs.exchange(self.root, "file", old, b"new")
        self.assertEqual(self.path.read_bytes(), b"foreign")
        self.assertEqual(caught.exception.recovery.read_bytes(), b"new")

    def test_foreign_target_before_recovery_keeps_both(self):
        old = self.original()
        with self.during_move(lambda: self.path.write_bytes(b"foreign"),
                              lambda: self.path.write_bytes(b"later")):
            with self.assertRaises(fs.Unverified) as caught:
                fs.exchange(self.root, "file", old, b"new")
        self.assertEqual(self.path.read_bytes(), b"later")
        self.assertEqual(caught.exception.recovery.read_bytes(), b"foreign")
        self.assertIn(str(self.path), str(caught.exception))

    def test_unknown_displaced_inode_is_not_installed(self):
        old = self.original()
        other = self.root / "other"
        other.write_bytes(b"unknown")

        def tamper():
            other.replace(next(self.root.glob(".publish-*")))

        with self.during_move(lambda: None, tamper), self.assertRaises(fs.Unverified) as caught:
            fs.exchange(self.root, "file", old, b"new")
        self.assertEqual(self.path.read_bytes(), b"new")
        self.assertEqual(caught.exception.recovery.read_bytes(), b"unknown")

    def test_invalid_leaf_cannot_publish_truncated_name(self):
        with self.assertRaises(ValueError):
            fs.create_exclusive(self.root, "file\0suffix", b"new")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_missing_native_exchange_never_overwrites(self):
        old = self.original()
        with patch.object(ctypes, "CDLL", return_value=object()):
            with self.assertRaises(NotImplementedError):
                fs.exchange(self.root, "file", old, b"new")
            with self.assertRaises(NotImplementedError):
                fs.create_exclusive(self.root, "second", b"new")
        self.assertEqual(fs.read_identity(self.root, "file"), (old, b"old"))
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_batch_interruption_still_recoverable(self):
        self.original()
        baseline = transaction.snapshot(self.root, ["file"])

        def interrupt(name):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            transaction.commit(self.root, {"file": transaction.File(b"new")},
                               baseline, checkpoint=interrupt)
        self.assertTrue(transaction.pending(self.root))
        self.assertTrue(transaction.recover(self.root))
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertFalse(transaction.pending(self.root))

    def test_write_failure_does_not_unlink_foreign_entry(self):
        import os

        def fail(fd):
            other = self.root / "other"
            other.write_bytes(b"foreign")
            other.replace(next(self.root.glob(".publish-*")))
            raise OSError("fsync failed")

        with patch.object(os, "fsync", fail), self.assertRaises(fs.Unverified) as caught:
            fs.create_exclusive(self.root, "file", b"new")
        self.assertFalse(self.path.exists())
        self.assertEqual(caught.exception.recovery.read_bytes(), b"foreign")

    def test_cleanup_preserves_replaced_entry(self):
        import os

        old = self.original()
        for swap in (False, True):
            other = self.root / "other"
            other.write_bytes(b"foreign")

            def inject(operation):
                def run(source, *args, **kwargs):
                    if str(source).startswith(".publish-") and other.exists():
                        other.replace(self.root / source)
                    return operation(source, *args, **kwargs)
                return run

            with self.subTest(swap=swap), patch.object(os, "unlink", inject(os.unlink)), \
                    patch.object(os, "rename", inject(os.rename)):
                with self.assertRaises(fs.RecoveryRequired) as caught:
                    if swap:
                        fs.exchange(self.root, "file", old, b"new")
                    else:
                        fs.create_exclusive(self.root, "file", b"new")
                self.assertEqual(caught.exception.recovery.read_bytes(), b"foreign")
                self.assertEqual(self.path.read_bytes(), b"new" if swap else b"old")

    def test_target_replaced_at_rollback_entry_stays_in_place(self):
        old = self.original()
        other = self.root / "other"
        other.write_bytes(b"later")
        move = fs._move

        def race(*args, **kwargs):
            if self.path.read_bytes() == b"old":
                self.path.write_bytes(b"foreign")
            else:
                other.replace(self.path)
            return move(*args, **kwargs)

        with patch.object(fs, "_move", race), self.assertRaises(fs.RecoveryRequired) as caught:
            fs.exchange(self.root, "file", old, b"new")
        self.assertEqual(self.path.read_bytes(), b"later")
        self.assertEqual(caught.exception.recovery.read_bytes(), b"foreign")

    def test_target_replaced_while_reading_isolated_original_keeps_both(self):
        import os

        old = self.original()
        other = self.root / "other"
        other.write_bytes(b"later")
        open_file = os.open

        def race(*args, **kwargs):
            fd = open_file(*args, **kwargs)
            if os.fstat(fd).st_ino == old.inode and any(self.root.glob(".discard-*")):
                other.replace(self.path)
            return fd

        with patch.object(os, "open", race), self.assertRaises(fs.RecoveryRequired) as caught:
            fs.exchange(self.root, "file", old, b"new")
        self.assertEqual(self.path.read_bytes(), b"later")
        recovery = caught.exception.recovery.relative_to(self.root)
        self.assertEqual(fs.read_identity(self.root, recovery), (old, b"old"))
