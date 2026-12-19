import os
import tempfile
import unittest
from pathlib import Path
from modules.core.foundation.agent import config as api


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_concurrent(self):
        p = self.root / ".docsconfig"
        p.write_bytes(b"# keep\r\nDOC_DIR=a\r\nX=x\r\n")
        doc = api.read(self.root)
        self.assertEqual(doc.unknown, ("X",))
        plan = api.plan(doc, {"DOC_DIR": "b"})
        self.assertEqual(p.read_bytes(), doc.raw)
        p.write_bytes(doc.raw.replace(b"a", b"c"))
        os.utime(p, ns=(doc.baseline.mtime_ns,) * 2)
        with self.assertRaisesRegex(ValueError, "BASELINE_MISMATCH"):
            api.apply(plan)
        self.assertIn(b"DIR=c", p.read_bytes())
        api.apply(api.plan(api.read(self.root), {"DOC_DIR": "b"}))
        self.assertEqual(p.read_bytes(), doc.raw.replace(b"a", b"b"))

    def test_invalid(self):
        p = self.root / ".docsconfig"
        p.write_text("KEY=a\nKEY=b\n")
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            api.read(self.root)

    def test_rollback(self):
        p = self.root / ".docsconfig"
        p.write_text("DOC_DIR=original\n")
        original = api.read(self.root)
        proposals = [api.plan(original, {"DOC_DIR": value}) for value in ("a", "b", "c")]
        api.apply(proposals[0])
        for stale in proposals[1:]:
            with self.assertRaisesRegex(ValueError, "BASELINE_MISMATCH"):
                api.apply(stale)
        current = api.read(self.root)
        self.assertEqual(current.values["DOC_DIR"], "a")
        api.apply(api.plan(current, original.values))
        self.assertEqual(api.read(self.root).baseline.digest, original.baseline.digest)
