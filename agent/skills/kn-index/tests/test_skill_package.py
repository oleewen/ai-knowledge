"""docs-indexing package contract: document map, preserve entity blocks, gated baseline."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "index.py"


class KnIndexPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-index"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("保留实体区块", text)
        self.assertIn("扫描基线", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("scanning.scan", text)
        self.assertIn("select_index_template", text)
        self.assertIn("advance_scan_baseline", text)
        self.assertIn("verify_index_acceptance", text)
        self.assertIn("federation_check", text)
        self.assertGreaterEqual(text.count("depth=args.depth"), 2)
        self.assertNotIn("docs-indexing", text)
        self.assertNotIn("def collect_candidates", text)

    def test_update_preserves_entity_block_and_does_not_advance_baseline(self):
        with tempfile.TemporaryDirectory(prefix="kn-index-") as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(
                "# Guide\n\n<!-- sdx-indexing:indexing_finished_ms=42 -->\n\n"
                "## 三、知识视角\n\n### 3.2 实体导航\n\n"
                "<!-- docs-build:entity-index:begin -->\nKEEP-ENTITY\n"
                "<!-- docs-build:entity-index:end -->\n\nHUMAN\n",
                encoding="utf-8",
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--repo", str(repo),
                 "--kind", "ordinary", "--guide", str(guide), "--body", "# New map\n"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--repo", str(repo),
                 "--kind", "ordinary", "--guide", str(guide), "--body", "# New map\n",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            text = guide.read_text(encoding="utf-8")
            self.assertIn("KEEP-ENTITY", text)
            self.assertIn("HUMAN", text)
            self.assertIn("indexing_finished_ms=42", text)
            self.assertNotEqual(text.strip(), "# New map")

    def test_baseline_requires_acceptance(self):
        with tempfile.TemporaryDirectory(prefix="kn-index-base-") as tmp:
            guide = Path(tmp) / "INDEX-GUIDE.md"
            guide.write_text("# Guide\n\nKEEP\n", encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--finished-ms", "99", "--coverage-ok", "--links-ok", "--scope-ok"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertNotIn("indexing_finished_ms=99", guide.read_text(encoding="utf-8"))
            flags_only = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--finished-ms", "99", "--coverage-ok", "--links-ok", "--blocks-ok", "--scope-ok"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(flags_only.returncode, 0)
            self.assertNotIn("indexing_finished_ms=99", guide.read_text(encoding="utf-8"))
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n"
                "| 需求 | 入口 |\n| --- | --- |\n"
                "| 项目说明 | [README.md](README.md) |\n"
                "| 协作契约 | [AGENTS.md](AGENTS.md) |\n\n"
                "## 二、目录结构\n\n- README.md\n- AGENTS.md\n\n"
                "## 三、索引边界\n\nKEEP\n",
                encoding="utf-8",
            )
            ok = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--repo", str(repo), "--finished-ms", "99"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("indexing_finished_ms=99", guide.read_text(encoding="utf-8"))

    def test_advance_rejects_substring_only_guide(self):
        with tempfile.TemporaryDirectory(prefix="kn-index-sub-") as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text("# INDEX-GUIDE\n", encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--repo", str(repo), "--finished-ms", "99",
                 "--coverage-ok", "--links-ok", "--blocks-ok", "--scope-ok"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertNotIn("indexing_finished_ms=99", guide.read_text(encoding="utf-8"))

    def test_generic_template_can_advance_with_source_files(self):
        with tempfile.TemporaryDirectory(prefix="kn-index-generic-") as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
            template = AGENT / "modules" / "knowledge" / "indexing" / "navigation" / "assets" / "index-guide-templates" / "generic.md"
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
            ok = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--repo", str(repo), "--finished-ms", "99", "--depth", "2"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("indexing_finished_ms=99", guide.read_text(encoding="utf-8"))

    def test_advance_uses_requested_scan_depth(self):
        with tempfile.TemporaryDirectory(prefix="kn-index-depth-") as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text("# App\n", encoding="utf-8")
            (repo / "app.py").write_text("print(1)\n", encoding="utf-8")
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(
                "# INDEX-GUIDE\n\n## 一、概览与入口\n\n[README.md](README.md)\n\n"
                "## 二、目录结构\n\n- README.md\n\n## 三、索引边界\n",
                encoding="utf-8",
            )
            shallow = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--repo", str(repo), "--finished-ms", "11", "--depth", "1"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(shallow.returncode, 0, shallow.stderr)
            payload = json.loads(shallow.stdout)
            self.assertEqual(payload["acceptance"].get("depth"), 1)
            self.assertNotIn("app.py", payload["acceptance"].get("candidates", []))
            deep = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "advance", "--guide", str(guide),
                 "--repo", str(repo), "--finished-ms", "22", "--depth", "2"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(deep.returncode, 0, deep.stderr)
            payload = json.loads(deep.stdout)
            self.assertEqual(payload["acceptance"].get("depth"), 2)
            self.assertIn("app.py", payload["acceptance"].get("candidates", []))

    def test_update_writes_declared_blocks_and_keeps_human(self):
        with tempfile.TemporaryDirectory(prefix="kn-index-blocks-") as tmp:
            repo = Path(tmp)
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text(
                "# Guide\n\n<!-- sdx-indexing:indexing_finished_ms=42 -->\n\n"
                "## 三、知识视角\n\n### 3.2 实体导航\n\n"
                "<!-- docs-build:entity-index:begin -->\nKEEP-ENTITY\n"
                "<!-- docs-build:entity-index:end -->\n\n"
                "<!-- docs-indexing:begin -->\nOLD-RUNTIME\n<!-- docs-indexing:end -->\n\n"
                "HUMAN\n",
                encoding="utf-8",
            )
            body = (
                "# New map\n\n## 三、知识视角\n\n### 3.2 实体导航\n\n"
                "<!-- docs-build:entity-index:begin -->\nNEW-ENTITY\n"
                "<!-- docs-build:entity-index:end -->\n\n"
                "<!-- docs-indexing:begin -->\nNEW-RUNTIME\n<!-- docs-indexing:end -->\n"
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--repo", str(repo),
                 "--kind", "ordinary", "--guide", str(guide), "--body", body],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--repo", str(repo),
                 "--kind", "ordinary", "--guide", str(guide), "--body", body,
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            text = guide.read_text(encoding="utf-8")
            self.assertIn("NEW-ENTITY", text)
            self.assertIn("NEW-RUNTIME", text)
            self.assertNotIn("OLD-RUNTIME", text)
            self.assertIn("HUMAN", text)
            self.assertIn("indexing_finished_ms=42", text)

    def test_federation_range_uses_public_check(self):
        manifest = (ROOT / "manifest.yaml").read_text(encoding="utf-8")
        self.assertIn("knowledge/federation", manifest)
        with tempfile.TemporaryDirectory(prefix="kn-index-fed-") as tmp:
            repo = Path(tmp)
            guide = repo / "INDEX-GUIDE.md"
            guide.write_text("# Guide\n", encoding="utf-8")
            (repo / "knowledge-links.yaml").write_text(
                "links:\n"
                "  - type: child\n"
                '    repository: "https://example.invalid/child.git"\n'
                '    path: "child"\n    dir: "docs"\n    name: "child"\n    label: "child"\n',
                encoding="utf-8",
            )
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--repo", str(repo),
                 "--kind", "ordinary", "--range", "federation",
                 "--guide", str(guide), "--body", "# New map\n"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertIn("federation", payload)
            self.assertFalse(payload["federation"].get("writes", True))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-index" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-build" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
