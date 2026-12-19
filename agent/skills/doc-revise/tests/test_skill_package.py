"""docs-revise package contract: retrieval is not write permission."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "revise.py"


class DocRevisePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "doc-revise"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("检索许可", text)
        self.assertIn("写入许可", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("discover_related_files", text)
        self.assertIn("plan_batches", text)
        self.assertIn("apply_replacements", text)
        self.assertIn("require_search_not_write", text)
        self.assertNotIn("docs-revise", text)
        self.assertNotIn("def discover_related_files", text)
        self.assertNotIn("def apply_replacements", text)

    def test_discover_does_not_write_related_files(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-discover-") as tmp:
            root = Path(tmp)
            main = root / "a.md"
            related = root / "b.md"
            main.write_text("main old term\n", encoding="utf-8")
            related.write_text("related old term\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "discover",
                 "--root", str(root), "--pattern", "old term",
                 "--files", "a.md,b.md"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertFalse(payload.get("writes", True))
            self.assertTrue(payload["candidates"])
            self.assertTrue(all(item.get("read_only") for item in payload["candidates"]))
            self.assertEqual(main.read_text(encoding="utf-8"), "main old term\n")
            self.assertEqual(related.read_text(encoding="utf-8"), "related old term\n")

    def test_search_authorization_does_not_write(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-search-") as tmp:
            root = Path(tmp)
            target = root / "a.md"
            related = root / "b.md"
            target.write_text("main old term\n", encoding="utf-8")
            related.write_text("related old term\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--root", str(root), "--intent", "term",
                 "--scope", "a.md", "--search",
                 "--changes", json.dumps({"a.md": {"old term": "new term"},
                                          "b.md": {"old term": "new term"}})],
                check=True, capture_output=True, text=True,
            ).stdout)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--root", str(root), "--intent", "term",
                 "--scope", "a.md", "--search",
                 "--changes", json.dumps({"a.md": {"old term": "new term"},
                                          "b.md": {"old term": "new term"}}),
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), "main old term\n")
            self.assertEqual(related.read_text(encoding="utf-8"), "related old term\n")

    def test_apply_writes_only_authorized_scope(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-apply-") as tmp:
            root = Path(tmp)
            target = root / "a.md"
            related = root / "b.md"
            target.write_text("main old term\n", encoding="utf-8")
            related.write_text("related old term\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--root", str(root), "--intent", "term",
                 "--scope", "a.md",
                 "--changes", json.dumps({"a.md": {"old term": "new term"}})],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--root", str(root), "--intent", "term",
                 "--scope", "a.md",
                 "--changes", json.dumps({"a.md": {"old term": "new term"}}),
                 "--authorized", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(target.read_text(encoding="utf-8"), "main new term\n")
            self.assertEqual(related.read_text(encoding="utf-8"), "related old term\n")

    def test_fact_change_hands_off_without_writing(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-fact-") as tmp:
            root = Path(tmp)
            target = root / "knowledge" / "fact.md"
            target.parent.mkdir()
            original = "支付限额 100\n"
            target.write_text(original, encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--root", str(root), "--intent", "fact",
                 "--scope", "knowledge/fact.md",
                 "--changes", json.dumps({"knowledge/fact.md": {"100": "200"}})],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertIn("kn-build", preview.stderr + preview.stdout)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_ordinary_fact_revision_stays_in_doc_revise(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-ordinary-fact-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            target.write_text("支付限额 100\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--root", str(root), "--intent", "fact",
                 "--scope", "guide.md",
                 "--changes", json.dumps({"guide.md": {"100": "200"}})],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertFalse(payload.get("handoff"))
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--root", str(root), "--intent", "fact",
                 "--scope", "guide.md",
                 "--changes", json.dumps({"guide.md": {"100": "200"}}),
                 "--authorized", "--approve", payload["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(target.read_text(encoding="utf-8"), "支付限额 200\n")

    def test_unknown_intent_does_not_handoff_as_fact(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-unknown-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            target.write_text("支付限额 100\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--root", str(root), "--intent", "修订说明",
                 "--scope", "guide.md",
                 "--changes", json.dumps({"guide.md": {"100": "200"}})],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertNotIn("kn-build", preview.stderr + preview.stdout)

    def test_unknown_intent_cannot_write_managed_knowledge(self):
        with tempfile.TemporaryDirectory(prefix="doc-revise-unknown-managed-") as tmp:
            root = Path(tmp)
            target = root / "knowledge" / "fact.md"
            target.parent.mkdir()
            original = "支付限额 100\n"
            target.write_text(original, encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--root", str(root), "--intent", "修订说明",
                 "--scope", "knowledge/fact.md",
                 "--changes", json.dumps({"knowledge/fact.md": {"100": "200"}})],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertIn("kn-build", preview.stderr + preview.stdout)
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--root", str(root), "--intent", "修订说明",
                 "--scope", "knowledge/fact.md",
                 "--changes", json.dumps({"knowledge/fact.md": {"100": "200"}}),
                 "--authorized", "--approve", "unused"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "doc-revise" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "doc-simplify" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
