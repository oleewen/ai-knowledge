"""Federation check is read-only and never repairs."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.federation import check as federation_check  # noqa: E402
from modules.knowledge.federation import slots  # noqa: E402


def _digest_tree(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(path.relative_to(root).as_posix().encode())
        if path.is_symlink():
            digest.update(b"->")
            digest.update(path.readlink().as_posix().encode())
        elif path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


class FederationCheckApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="federation-check-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.doc = self.root / "docs"
        self.doc.mkdir()
        (self.doc / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: child\n"
            '    repository: "https://example.invalid/child.git"\n'
            '    path: "${WORK_SPACE}/child"\n'
            '    dir: "docs"\n'
            '    name: "child"\n'
            '    label: "child"\n',
            encoding="utf-8",
        )
        child = self.root / "child" / "docs"
        child.mkdir(parents=True)
        slot = slots.slot_path(self.doc, "application", "child")
        slot.parent.mkdir()
        slot.symlink_to(child)

    def test_check_and_view_are_exported(self):
        self.assertTrue(callable(getattr(federation_check, "check", None)))
        self.assertTrue(callable(getattr(federation_check, "view", None)))

    def test_check_is_read_only_and_does_not_repair(self):
        slot = slots.slot_path(self.doc, "application", "child")
        slot.unlink()
        before = _digest_tree(self.root)
        report = federation_check.check(self.doc)
        after = _digest_tree(self.root)
        self.assertEqual(before, after)
        self.assertFalse(report["repaired"])
        self.assertFalse(report["writes"])
        self.assertFalse(slot.exists())
        self.assertTrue(report["findings"])

    def test_view_is_read_only(self):
        before = _digest_tree(self.root)
        viewed = federation_check.view(self.doc)
        after = _digest_tree(self.root)
        self.assertEqual(before, after)
        self.assertFalse(viewed["writes"])
        self.assertTrue(viewed["entries"])


if __name__ == "__main__":
    unittest.main()
