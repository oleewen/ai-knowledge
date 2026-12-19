"""docs-tag package contract: user selection, third-column protection, candidate-only."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "tag.py"


class KnTagPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-tag"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("不改第三列", text)
        self.assertIn("用户选词", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("discover_candidates", text)
        self.assertIn("select_keywords", text)
        self.assertIn("apply_tag_update", text)
        self.assertNotIn("docs-tag", text)
        self.assertNotIn("keyword_tag.py", text)
        self.assertNotIn("def discover_candidates", text)

    def test_discover_does_not_write_vocabulary(self):
        with tempfile.TemporaryDirectory(prefix="kn-tag-") as tmp:
            overview = Path(tmp) / "order-overview.md"
            original = (
                "# Overview\n\n| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
                "| 支付 | 支持退款 | [A] |\n"
            )
            overview.write_text(original, encoding="utf-8")
            discovered = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "discover", "--file", str(overview),
                 "--keywords", "支付", "--corpus", "支付 订单 退款"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertTrue(discovered["candidates"])
            self.assertFalse(discovered.get("writes", True))
            self.assertEqual(overview.read_text(encoding="utf-8"), original)

    def test_apply_requires_user_selection_and_keeps_third_column(self):
        with tempfile.TemporaryDirectory(prefix="kn-tag-write-") as tmp:
            overview = Path(tmp) / "order-overview.md"
            original = (
                "# Overview\n\n| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
                "| 支付 | 支持退款 | [A] |\n\n## 人工说明\n\nKEEP\n"
            )
            overview.write_text(original, encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--file", str(overview),
                 "--keywords", "支付", "--corpus", "支付 订单 退款"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(overview.read_text(encoding="utf-8"), original)
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--file", str(overview),
                 "--keywords", "支付", "--corpus", "支付 订单 退款", "--selected", "订单"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--file", str(overview),
                 "--keywords", "支付", "--corpus", "支付 订单 退款", "--selected", "订单",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            updated = overview.read_text(encoding="utf-8")
            self.assertIn("[A]", updated)
            self.assertIn("KEEP", updated)
            self.assertIn("订单", updated)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-tag" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-extract" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
