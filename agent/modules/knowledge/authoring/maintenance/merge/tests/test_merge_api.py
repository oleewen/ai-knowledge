"""Merge tests: chunking, per-item resolution, unadopted content and source safe."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.maintenance import merge as m  # noqa: E402


class MergeApiTests(unittest.TestCase):
    def test_chunk_document_by_h2_h3(self):
        chunks = m.chunk_document("# Guide\n\n## A\n\nbody a\n\n### A1\n\nsub\n\n## B\n\nbody b\n")
        self.assertEqual([c.heading for c in chunks], ["A", "A1", "B"])
        self.assertEqual([c.level for c in chunks], [2, 3, 2])

    def test_unadopted_content_is_preserved_and_source_untouched(self):
        source = "## Payment\n\nNew fact.\n\n## Skipme\n\nShould not appear.\n"
        target = "# Guide\n\n## Payment\n\nOld fact.\n\n## Keep\n\nKEEP\n"
        chunks = m.chunk_document(source)
        plan = m.plan_merge(source, target, [m.Resolution(0, "adopt"), m.Resolution(1, "skip")])
        result = m.apply_merge(target, plan)
        self.assertIn("New fact.", result)
        self.assertNotIn("Should not appear.", result)
        self.assertIn("KEEP", result)
        # source stayed a plain string (no mutation)
        self.assertEqual(source, "## Payment\n\nNew fact.\n\n## Skipme\n\nShould not appear.\n")

    def test_conflict_blocks_write(self):
        source = "## Payment\n\nNew fact.\n"
        chunks = m.chunk_document(source)
        plan = m.plan_merge(source, "", [m.Resolution(0, "conflict", "conflicting definition")])
        with self.assertRaises(m.MergeError):
            m.apply_merge("", plan)
        with self.assertRaises(m.MergeError):
            m.plan_merge(source, "", [])

    def test_write_requires_authorization_and_baseline(self):
        with self.assertRaises(m.MergeError):
            m.require_write(authorized=False, baseline_ok=True)
        with self.assertRaises(m.MergeError):
            m.require_write(authorized=True, baseline_ok=False)
        m.require_write(authorized=True, baseline_ok=True)

    def test_missing_target_hands_off_without_creating(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "missing.md"
            source.write_text("## Payment\n\nNew fact.\n", encoding="utf-8")
            with self.assertRaises(m.MergeError) as raised:
                m.preview_document_merge(source, target, [m.Resolution(0, "adopt")])
            self.assertIn("不新建", str(raised.exception))
            self.assertFalse(target.exists())
            self.assertEqual(source.read_text(encoding="utf-8"), "## Payment\n\nNew fact.\n")

    def test_document_merge_writes_only_adopted_and_keeps_source(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "guide.md"
            source_text = "## Payment\n\nNew fact.\n\n## Skipme\n\nShould not appear.\n"
            target_text = "# Guide\n\n## Payment\n\nOld fact.\n\n## Keep\n\nKEEP\n"
            source.write_text(source_text, encoding="utf-8")
            target.write_text(target_text, encoding="utf-8")
            preview = m.preview_document_merge(
                source, target, [m.Resolution(0, "adopt"), m.Resolution(1, "skip")],
            )
            self.assertFalse(preview["writes"])
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            result = m.apply_document_merge(
                source, target, [m.Resolution(0, "adopt"), m.Resolution(1, "skip")],
                authorized=True, baseline=preview["baseline"],
            )
            written = target.read_text(encoding="utf-8")
            self.assertIn("New fact.", written)
            self.assertNotIn("Should not appear.", written)
            self.assertIn("KEEP", written)
            self.assertEqual(source.read_text(encoding="utf-8"), source_text)
            self.assertTrue(result["writes"])

    def test_managed_write_requires_governance_gate(self):
        import hashlib
        import tempfile
        from pathlib import Path

        from modules.knowledge.authoring.authoring import governance as g

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "knowledge" / "chapter.md"
            target.parent.mkdir()
            source_text = "## Payment\n\nNew fact.\n"
            target_text = "# Chapter\n\n## Payment\n\nOld fact.\n"
            source.write_text(source_text, encoding="utf-8")
            target.write_text(target_text, encoding="utf-8")
            preview = m.preview_document_merge(source, target, [m.Resolution(0, "adopt")])
            with self.assertRaises(m.MergeError):
                m.apply_document_merge(
                    source, target, [m.Resolution(0, "adopt")],
                    authorized=True, baseline=preview["baseline"],
                )
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            failed = g.evaluate_gate(
                conflicts=(g.Conflict("SEMANTIC", "OPEN", "payment"),),
                scan_scope={"HARD": ("knowledge",), "SEMANTIC": ("knowledge",), "POSSIBLE": ()},
                sources=(("source.md", hashlib.sha256(source_text.encode()).hexdigest()),),
                targets=(("knowledge/chapter.md", hashlib.sha256(target_text.encode()).hexdigest()),),
                authorization="merge-1",
            )
            with self.assertRaises(m.MergeError):
                m.apply_document_merge(
                    source, target, [m.Resolution(0, "adopt")],
                    authorized=True, baseline=preview["baseline"], gate=failed,
                )
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            passed = g.evaluate_gate(
                scan_scope={"HARD": ("knowledge",), "SEMANTIC": ("knowledge",), "POSSIBLE": ("knowledge",)},
                sources=(("source.md", hashlib.sha256(source_text.encode()).hexdigest()),),
                targets=(("knowledge/chapter.md", hashlib.sha256(target_text.encode()).hexdigest()),),
                authorization="merge-1",
            )
            result = m.apply_document_merge(
                source, target, [m.Resolution(0, "adopt")],
                authorized=True, baseline=preview["baseline"], gate=passed,
            )
            self.assertTrue(result["writes"])
            self.assertIn("New fact.", target.read_text(encoding="utf-8"))

    def test_managed_write_rejects_forged_or_stale_gate(self):
        import hashlib
        import tempfile
        from pathlib import Path

        from modules.knowledge.authoring.authoring import governance as g

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "knowledge" / "chapter.md"
            target.parent.mkdir()
            source_text = "## Payment\n\nNew fact.\n"
            target_text = "# Chapter\n\n## Payment\n\nOld fact.\n"
            source.write_text(source_text, encoding="utf-8")
            target.write_text(target_text, encoding="utf-8")
            preview = m.preview_document_merge(source, target, [m.Resolution(0, "adopt")])
            forged = g.GateRecord(result="PASS", write_authorization="forged")
            with self.assertRaises(m.MergeError):
                m.apply_document_merge(
                    source, target, [m.Resolution(0, "adopt")],
                    authorized=True, baseline=preview["baseline"], gate=forged,
                )
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            incomplete = {"result": "PASS", "write_authorization": "merge-1"}
            with self.assertRaises(m.MergeError):
                m.apply_document_merge(
                    source, target, [m.Resolution(0, "adopt")],
                    authorized=True, baseline=preview["baseline"], gate=incomplete,
                )
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            forged_hashes = {
                "result": "PASS",
                "reason": "冲突已闭合且快照与授权有效",
                "scan_scope": {"HARD": ["knowledge"], "SEMANTIC": ["knowledge"], "POSSIBLE": ["knowledge"]},
                "conflicts": [],
                "write_authorization": "merge-1",
                "source_snapshots": [{"path": "source.md", "sha256": "a"}],
                "target_snapshots": [{"path": "knowledge/chapter.md", "sha256": "b"}],
            }
            with self.assertRaises(m.MergeError):
                m.apply_document_merge(
                    source, target, [m.Resolution(0, "adopt")],
                    authorized=True, baseline=preview["baseline"], gate=forged_hashes,
                )
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            stale = g.evaluate_gate(
                scan_scope={"HARD": ("knowledge",), "SEMANTIC": ("knowledge",), "POSSIBLE": ("knowledge",)},
                sources=(("source.md", hashlib.sha256(source_text.encode()).hexdigest()),),
                targets=(("knowledge/chapter.md", hashlib.sha256(target_text.encode()).hexdigest()),),
                authorization="merge-1",
            )
            target.write_text(target_text + "\nchanged\n", encoding="utf-8")
            preview_stale = m.preview_document_merge(source, target, [m.Resolution(0, "adopt")])
            with self.assertRaises(m.MergeError):
                m.apply_document_merge(
                    source, target, [m.Resolution(0, "adopt")],
                    authorized=True, baseline=preview_stale["baseline"], gate=stale,
                )
            self.assertIn("changed", target.read_text(encoding="utf-8"))
            self.assertNotIn("New fact.", target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
