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

    def test_advance_baseline_requires_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            guide = Path(tmp) / "INDEX-GUIDE.md"
            original = "# Guide\n\nKEEP\n"
            guide.write_text(original, encoding="utf-8")
            with self.assertRaises(ValueError):
                scanning.advance_scan_baseline(
                    guide, 111, coverage_ok=True, links_ok=False, blocks_ok=True, scope_ok=True)
            self.assertEqual(guide.read_text(encoding="utf-8"), original)
            (Path(tmp) / "README.md").write_text("# App\n", encoding="utf-8")
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n[README.md](README.md)\n\n"
                "## 二、目录结构\n\n- README.md\n\n## 三、索引边界\n\nKEEP\n",
                encoding="utf-8",
            )
            scanning.advance_scan_baseline(
                guide, 222, coverage_ok=True, links_ok=True, blocks_ok=True, scope_ok=True,
                repo=Path(tmp),
            )
            self.assertEqual(scanning.read_baseline_ms(guide), 222)
            self.assertIn("KEEP", guide.read_text(encoding="utf-8"))

    def test_verify_index_acceptance_inspects_guide(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text("# Guide\n\nKEEP\n", encoding="utf-8")
            failed = scanning.verify_index_acceptance(guide, repo=repo)
            self.assertFalse(failed["writes"])
            self.assertFalse(all(failed[key] for key in ("coverage_ok", "links_ok", "blocks_ok", "scope_ok")))
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n[README.md](README.md)\n\n"
                "## 二、目录结构\n\n- README.md\n\n## 三、索引边界\n",
                encoding="utf-8",
            )
            passed = scanning.verify_index_acceptance(guide, repo=repo)
            self.assertTrue(passed["scope_ok"])
            self.assertTrue(passed["coverage_ok"])
            self.assertTrue(passed["links_ok"])
            self.assertTrue(passed["blocks_ok"])

    def test_verify_rejects_filename_or_substring_only_guide(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text("# INDEX-GUIDE\n", encoding="utf-8")
            result = scanning.verify_index_acceptance(guide, repo=repo)
            self.assertFalse(result["writes"])
            self.assertIn("candidates", result)
            self.assertTrue(result["candidates"])
            self.assertFalse(result["scope_ok"] and result["coverage_ok"])
            self.assertFalse(result["coverage_ok"])
            self.assertTrue(result.get("coverage_gaps"))

    def test_verify_coverage_requires_scan_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            (repo / "notes.md").write_text("# Notes\n", encoding="utf-8")
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n[README.md](README.md)\n\n"
                "## 二、目录结构\n\n## 三、索引边界\n",
                encoding="utf-8",
            )
            missing = scanning.verify_index_acceptance(guide, repo=repo)
            self.assertFalse(missing["coverage_ok"])
            self.assertTrue(any("notes.md" in str(item) for item in missing.get("coverage_gaps", [])))
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n"
                "[README.md](README.md) [notes.md](notes.md)\n\n"
                "## 二、目录结构\n\n- README.md\n- notes.md\n\n## 三、索引边界\n",
                encoding="utf-8",
            )
            passed = scanning.verify_index_acceptance(guide, repo=repo)
            self.assertTrue(passed["scope_ok"])
            self.assertTrue(passed["coverage_ok"])
            self.assertFalse(passed.get("coverage_gaps"))

    def test_ordinary_repo_coverage_ignores_source_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
            (repo / "web.js").write_text("console.log(1)\n", encoding="utf-8")
            template = (
                Path(__file__).resolve().parents[2]
                / "navigation" / "assets" / "index-guide-templates" / "generic.md"
            )
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
            result = scanning.verify_index_acceptance(guide, repo=repo, depth=2)
            self.assertTrue(result["scope_ok"])
            self.assertIn("app.py", result["candidates"])
            self.assertTrue(result["coverage_ok"], result.get("coverage_gaps"))
            self.assertFalse(result.get("coverage_gaps"))
            self.assertTrue(result["links_ok"])
            self.assertTrue(result["blocks_ok"])

    def test_verify_records_requested_depth(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n[README.md](README.md)\n\n"
                "## 二、目录结构\n\n- README.md\n\n## 三、索引边界\n",
                encoding="utf-8",
            )
            shallow = scanning.verify_index_acceptance(guide, repo=repo, depth=1)
            deep = scanning.verify_index_acceptance(guide, repo=repo, depth=2)
            self.assertEqual(shallow.get("depth"), 1)
            self.assertEqual(deep.get("depth"), 2)
            self.assertNotIn("app.py", shallow["candidates"])
            self.assertIn("app.py", deep["candidates"])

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
