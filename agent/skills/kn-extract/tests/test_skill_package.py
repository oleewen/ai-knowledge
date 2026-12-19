"""docs-extract package contract: Overview vocabulary, retain unrelated, no Tag required."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "extract.py"


class KnExtractPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-extract"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("保留无关候选", text)
        manifest = (ROOT / "manifest.yaml").read_text(encoding="utf-8")
        self.assertNotIn("maintenance/tag", manifest)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("extract.extract", text)
        self.assertIn("read_vocabulary", text)
        self.assertIn("retain_unrelated", text)
        self.assertIn("replace_table", text)
        self.assertNotIn("docs-extract", text)
        self.assertNotIn("maintenance.tag", text)
        self.assertNotIn("def ingest", text)

    def test_preview_consumes_overview_vocabulary_and_retains_unrelated(self):
        with tempfile.TemporaryDirectory(prefix="kn-extract-") as tmp:
            root = Path(tmp)
            overview = root / "order-overview.md"
            overview.write_text(
                "# Overview\n\n### 文档关键词\n```yaml\nkeywords:\n  - 支付\n```\n\n"
                "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n| 库存 | 预留 |  |\n",
                encoding="utf-8",
            )
            source = root / "design.md"
            source.write_text("# 支付\n退款流程说明\n# 库存\n无关章节\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--overview", str(overview),
                 "--sources", str(source), "--strategy", "keyword"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertFalse(preview.get("writes", True))
            keys = [item["key"] for item in preview["candidates"]]
            self.assertTrue(any("支付" in item["text"] or "退款" in item["text"] for item in preview["candidates"]))
            retained = preview.get("retained") or []
            self.assertTrue(any(item.get("key") == "库存" for item in retained))
            self.assertIn("库存", overview.read_text(encoding="utf-8"))
            self.assertTrue(keys)

    def test_apply_writes_delta_without_requiring_tag(self):
        with tempfile.TemporaryDirectory(prefix="kn-extract-write-") as tmp:
            root = Path(tmp)
            overview = root / "order-overview.md"
            overview.write_text(
                "# Overview\n\n### 文档关键词\n```yaml\nkeywords:\n  - 支付\n```\n\n"
                "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n| 库存 | 预留 |  |\n",
                encoding="utf-8",
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--overview", str(overview),
                 "--sources", "inline:支付退款流程", "--strategy", "hybrid"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--overview", str(overview),
                 "--sources", "inline:支付退款流程", "--strategy", "hybrid",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            text = overview.read_text(encoding="utf-8")
            self.assertIn("库存", text)
            self.assertIn("[A]", text)

    def test_apply_preserves_human_appendix_after_table(self):
        with tempfile.TemporaryDirectory(prefix="kn-extract-keep-") as tmp:
            root = Path(tmp)
            overview = root / "order-overview.md"
            overview.write_text(
                "# Overview\n\n### 文档关键词\n```yaml\nkeywords:\n  - 支付\n```\n\n"
                "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n| 库存 | 预留 |  |\n\n"
                "## 人工说明\n\nKEEP\n",
                encoding="utf-8",
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--overview", str(overview),
                 "--sources", "inline:支付退款流程", "--strategy", "hybrid"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--overview", str(overview),
                 "--sources", "inline:支付退款流程", "--strategy", "hybrid",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            text = overview.read_text(encoding="utf-8")
            self.assertIn("KEEP", text)
            self.assertIn("## 人工说明", text)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-extract" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-distill" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
