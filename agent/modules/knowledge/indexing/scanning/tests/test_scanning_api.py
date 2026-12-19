"""Scanning package standalone tests: candidates, anchors, no-cache and code-block safety."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.indexing import scanning  # noqa: E402


class ScanningApiTests(unittest.TestCase):
    def test_collect_candidates_respects_depth_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text("x", encoding="utf-8")
            (root / "b.py").write_text("x", encoding="utf-8")
            (root / "c.log").write_text("x", encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "x.md").write_text("x", encoding="utf-8")
            self.assertEqual(scanning.collect_candidates(root, 1), [Path("a.md")])
            self.assertEqual(
                sorted(str(p) for p in scanning.collect_candidates(root, 2)),
                ["a.md", "b.py"],
            )
            with self.assertRaises(ValueError):
                scanning.collect_candidates(root / "missing", 1)

    def test_anchor_roundtrip_and_code_fence_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            guide = Path(tmp) / "INDEX-GUIDE.md"
            guide.write_text(
                "# Guide\n\n```html\n<!-- sdx-indexing:indexing_finished_ms=99 -->\n```\n\nbody\n",
                encoding="utf-8",
            )
            self.assertEqual(scanning.read_baseline_ms(guide), 0)
            scanning.write_anchor(guide, 1234)
            self.assertEqual(scanning.read_baseline_ms(guide), 1234)
            text = guide.read_text(encoding="utf-8")
            self.assertIn("indexing_finished_ms=99", text)  # fenced example preserved
            scanning.write_anchor(guide, 5678)
            self.assertEqual(scanning.read_baseline_ms(guide), 5678)
            self.assertEqual(text.count("indexing_finished_ms=99"), 1)

    def test_unclosed_fence_blocks_append_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            guide = Path(tmp) / "INDEX-GUIDE.md"
            original = b"# Guide\n\n```\nunclosed\n"
            guide.write_bytes(original)
            with self.assertRaises(ValueError):
                scanning.write_anchor(guide, 1)
            self.assertEqual(guide.read_bytes(), original)

    def test_scan_rewrite_is_idempotent_and_preserves_other_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            docs = repo / "docs"
            docs.mkdir(parents=True)
            guide = docs / "INDEX-GUIDE.md"
            guide.write_text("# Guide\n\nKEEP\n", encoding="utf-8")
            (docs / "knowledge").mkdir()
            (docs / "knowledge" / "a.md").write_text("a", encoding="utf-8")
            args = dict(doc_root=docs, mode="full", depth=1, output=guide)
            code, report = scanning.scan(repo, rewrite=True, **args)
            self.assertEqual(code, 0)
            first = guide.read_text(encoding="utf-8")
            self.assertEqual(scanning.read_baseline_ms(guide), 0)
            self.assertIn("KEEP", first)
            self.assertEqual(first.count("docs-indexing:begin"), 1)
            scanning.scan(repo, rewrite=True, **args)
            second = guide.read_text(encoding="utf-8")
            # Still exactly one managed block; non-managed bytes preserved.
            self.assertEqual(second.count("docs-indexing:begin"), 1)
            self.assertIn("KEEP\n", second)
            self.assertEqual(second[:second.index("<!-- docs-indexing:begin -->")],
                             first[:first.index("<!-- docs-indexing:begin -->")])

    def test_scan_dry_run_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            docs = repo / "docs"
            (docs / "knowledge").mkdir(parents=True)
            guide = docs / "INDEX-GUIDE.md"
            code, report = scanning.scan(repo, doc_root=docs, mode="full", depth=1,
                                         output=guide, dry_run=True)
            self.assertEqual(code, 0)
            self.assertFalse(guide.exists())
            self.assertIn("候选文件统计", report)


if __name__ == "__main__":
    unittest.main()
