import tempfile
import unittest
from pathlib import Path
from modules.core.foundation.agent import resources as api


def manifest(kind):
    return (f"schema: 2\nkind: {kind}\nname: a\nversion: 2026.1219.1\ncontract: 1.0.0\n"
            "exports: {data: file}\ndistribution: {include: [file]}\n")


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_boundary(self):
        p = self.root / "modules/a"
        p.mkdir(parents=True)
        (p / "manifest.yaml").write_text(manifest("module"))
        (p / "file").symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "SYMLINK_ESCAPE"):
            api.resolve_export(self.root, "a", "data")
        with self.assertRaisesRegex(ValueError, "NOT_DECLARED"):
            api.resolve_export(self.root, "a", "hidden")

    def test_digest(self):
        import hashlib
        p = self.root / "skills" / "a"
        p.mkdir(parents=True)
        (p / "manifest.yaml").write_text(manifest("skill"))
        (p / "file").write_bytes(b"data")
        digest = hashlib.sha256(b"data").hexdigest()
        self.assertEqual(api.verify(self.root, "a", "data", digest), p / "file")
        with self.assertRaisesRegex(ValueError, "DIGEST_MISMATCH"):
            api.verify(self.root, "a", "data", "changed")
