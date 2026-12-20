"""doc-simplify package contract: keep facts and exceptions."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "simplify.py"

ORIGINAL = (
    "# Guide\n\n"
    "## 1. Scope\n\n"
    "支付必须先授权。例外：内部对账可跳过。\n\n"
    "套话套话套话。\n"
)
PROPOSED = (
    "# Guide\n\n"
    "## 1. Scope\n\n"
    "支付必须先授权。例外：内部对账可跳过。\n"
)


class DocSimplifyPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "doc-simplify"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("保留事实和例外", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_simplify", text)
        self.assertIn("apply_simplify", text)
        self.assertIn("require_citation_source", text)
        self.assertNotIn("docs-simplify", text)
        self.assertNotIn("def preview_simplify", text)
        self.assertNotIn("def apply_simplify", text)

    def test_apply_keeps_facts_and_exceptions(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-keep-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            target.write_text(ORIGINAL, encoding="utf-8")
            proposed.write_text(PROPOSED, encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertFalse(preview.get("writes", True))
            self.assertEqual(target.read_text(encoding="utf-8"), ORIGINAL)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--target", str(target), "--proposed", str(proposed),
                 "--authorized", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            written = target.read_text(encoding="utf-8")
            self.assertIn("支付必须先授权。", written)
            self.assertIn("例外：内部对账可跳过。", written)
            self.assertIn("## 1. Scope", written)
            self.assertNotIn("套话套话套话。", written)

    def test_dropping_exception_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-drop-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            target.write_text(ORIGINAL, encoding="utf-8")
            proposed.write_text("# Guide\n\n## 1. Scope\n\n支付必须先授权。\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), ORIGINAL)

    def test_dedup_requires_confirmed_citation_source(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-dedup-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            target.write_text(ORIGINAL, encoding="utf-8")
            proposed.write_text(PROPOSED, encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed), "--dedup"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), ORIGINAL)
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed),
                 "--dedup", "--citation-confirmed"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)

    def test_dropping_unmarked_fact_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-fact-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            original = "# Guide\n\n超时时间为 30 秒。\n\n套话。\n"
            target.write_text(original, encoding="utf-8")
            proposed.write_text("# Guide\n\n套话。\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_dropping_numbered_heading_or_fence_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-units-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            original = "# Guide\n\n## 1. Scope\n\n超时时间为 10 秒。\n\n```\nkeep-command --flag\n```\n"
            target.write_text(original, encoding="utf-8")
            proposed.write_text("# Guide\n\n## Scope\n\n超时时间为 10 秒。\n\nkeep-command --flag\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_dropping_unnumbered_heading_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-heading-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            original = "# Guide\n\n## Payment\n\nBody stays.\n"
            target.write_text(original, encoding="utf-8")
            proposed.write_text("# Guide\n\nBody stays.\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_dropping_constraint_with_shared_anchors_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-constraint-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            original = "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n"
            target.write_text(original, encoding="utf-8")
            proposed.write_text("# Guide\n\n支付失败时通知授权人。\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(preview.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_dropping_or_inverting_constraint_fragment_is_rejected(self):
        cases = (
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n先授权。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n先授权即可跳过。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先完成对账。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n内部对账可延后。\n\n内部对账需要记录。\n",
            ),
        )
        for original, proposed_text in cases:
            with self.subTest(proposed=proposed_text):
                with tempfile.TemporaryDirectory(prefix="doc-simplify-invert-") as tmp:
                    root = Path(tmp)
                    target = root / "guide.md"
                    proposed = root / "proposed.md"
                    target.write_text(original, encoding="utf-8")
                    proposed.write_text(proposed_text, encoding="utf-8")
                    preview = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), "preview",
                         "--target", str(target), "--proposed", str(proposed)],
                        check=False, capture_output=True, text=True,
                    )
                    self.assertNotEqual(preview.returncode, 0)
                    self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_substring_modality_inversions_are_rejected(self):
        cases = (
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先授权不是必须的。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n并非必须。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n非必须。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先授权须知。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n例外：内部对账不可跳过。\n\n内部对账需要记录。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n例外：内部对账不得跳过。\n\n内部对账需要记录。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n例外：内部对账禁止跳过。\n\n内部对账需要记录。\n",
            ),
            (
                "# Guide\n\n禁止跳过审批。\n",
                "# Guide\n\n跳过审批不是禁止的。\n",
            ),
            (
                "# Guide\n\n不得跳过授权。\n",
                "# Guide\n\n跳过授权不是不得的。\n",
            ),
        )
        for original, proposed_text in cases:
            with self.subTest(proposed=proposed_text):
                with tempfile.TemporaryDirectory(prefix="doc-simplify-modality-") as tmp:
                    root = Path(tmp)
                    target = root / "guide.md"
                    proposed = root / "proposed.md"
                    target.write_text(original, encoding="utf-8")
                    proposed.write_text(proposed_text, encoding="utf-8")
                    preview = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), "preview",
                         "--target", str(target), "--proposed", str(proposed)],
                        check=False, capture_output=True, text=True,
                    )
                    self.assertNotEqual(preview.returncode, 0)
                    self.assertEqual(target.read_text(encoding="utf-8"), original)
                    authorized = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), "preview",
                         "--target", str(target), "--proposed", str(proposed),
                         "--semantic-authorized"],
                        check=False, capture_output=True, text=True,
                    )
                    self.assertNotEqual(authorized.returncode, 0)
                    self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_uncatalogued_modality_inversions_are_rejected(self):
        cases = (
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先授权未必须。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先授权没有必须。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先授权并非是必须的。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付何须先授权。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n",
                "# Guide\n\n支付先授权不是必须的。\n\n支付失败时通知授权人。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n内部对账可跳过，不例外。\n\n内部对账需要记录。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n内部对账可跳过，无例外。\n\n内部对账需要记录。\n",
            ),
            (
                "# Guide\n\n例外：内部对账可跳过。\n\n内部对账需要记录。\n",
                "# Guide\n\n内部对账可跳过，没有例外。\n\n内部对账需要记录。\n",
            ),
            (
                "# Guide\n\n禁止跳过审批。\n",
                "# Guide\n\n跳过审批未被禁止。\n",
            ),
            (
                "# Guide\n\n禁止跳过审批。\n",
                "# Guide\n\n跳过审批未禁止。\n",
            ),
            (
                "# Guide\n\n禁止跳过审批。\n",
                "# Guide\n\n跳过审批没有禁止。\n",
            ),
            (
                "# Guide\n\n不得跳过授权。\n",
                "# Guide\n\n跳过授权未不得。\n",
            ),
        )
        for original, proposed_text in cases:
            with self.subTest(proposed=proposed_text):
                with tempfile.TemporaryDirectory(prefix="doc-simplify-uncatalogued-") as tmp:
                    root = Path(tmp)
                    target = root / "guide.md"
                    proposed = root / "proposed.md"
                    target.write_text(original, encoding="utf-8")
                    proposed.write_text(proposed_text, encoding="utf-8")
                    preview = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), "preview",
                         "--target", str(target), "--proposed", str(proposed)],
                        check=False, capture_output=True, text=True,
                    )
                    self.assertNotEqual(preview.returncode, 0)
                    self.assertEqual(target.read_text(encoding="utf-8"), original)
                    preview_payload = json.loads(preview.stdout or "{}")
                    applied = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), "apply",
                         "--target", str(target), "--proposed", str(proposed),
                         "--authorized", "--approve", preview_payload.get("approval", "missing")],
                        check=False, capture_output=True, text=True,
                    )
                    self.assertNotEqual(applied.returncode, 0)
                    self.assertEqual(target.read_text(encoding="utf-8"), original)

        with tempfile.TemporaryDirectory(prefix="doc-simplify-reword-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            original = "# Guide\n\n支付必须先授权。\n\n支付失败时通知授权人。\n"
            reworded = "# Guide\n\n须先授权后才能支付。\n\n支付失败时通知授权人。\n"
            target.write_text(original, encoding="utf-8")
            proposed.write_text(reworded, encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--target", str(target), "--proposed", str(proposed),
                 "--authorized", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(target.read_text(encoding="utf-8"), reworded)

    def test_apply_rejects_changed_target_baseline(self):
        with tempfile.TemporaryDirectory(prefix="doc-simplify-baseline-") as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            proposed = root / "proposed.md"
            target.write_text(ORIGINAL, encoding="utf-8")
            proposed.write_text(PROPOSED, encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--target", str(target), "--proposed", str(proposed)],
                check=True, capture_output=True, text=True,
            ).stdout)
            target.write_text(ORIGINAL + "\n并发追加段。\n", encoding="utf-8")
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--target", str(target), "--proposed", str(proposed),
                 "--authorized", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertIn("并发追加段。", target.read_text(encoding="utf-8"))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "doc-simplify" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "doc-revise" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
