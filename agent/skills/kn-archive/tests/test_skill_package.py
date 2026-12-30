"""kn-archive package contract: chapter first, missing build keeps handoff open."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "archive.py"


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class KnArchivePackageTests(unittest.TestCase):
    def test_stage_preview_rejects_invalid_clause_hosts(self):
        for target in ("UNKNOWN-A#R1", "AC-001#1", "AS-C#R1", "MS-B#R1",
                       "MS-B/API-C#R1", "MS-B/APP-A/AS-C#R1", "APP-A/FT-A#R1"):
            with self.subTest(target=target):
                data = {"links": {"FR-1": [target]}}
                result = subprocess.run([sys.executable, SCRIPT, "stage-preview"],
                                        input=json.dumps(data), text=True, capture_output=True)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.strip())

    def test_archive_cli_blocks_conflicts(self):
        fact = dict(subject="APP-A/MS-B/AS-C", scope="refund", version="1",
                    effective="2026-01-01", verified_at="2026-01-02",
                    recorded_at="2026-01-03", evidence="legacy.py:42",
                    kind="current", value="315s", capability="AC-A")
        data = {"existing": [fact], "incoming": [dict(fact, value="5s")]}
        result = subprocess.run([sys.executable, SCRIPT, "stage-preview"],
                                input=json.dumps(data), text=True, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        plan = json.loads(result.stdout)
        self.assertFalse(plan["writes"])
        self.assertEqual(plan["add"], [])
        self.assertEqual(len(plan["conflicts"]), 2)

    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-archive"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("交接不自动推动下一阶段", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("archive_chapter", text)
        self.assertIn("settlement.prepare", text)
        self.assertIn("baseline_matches", text)
        self.assertIn("apply_preview", text)
        self.assertIn("persist_plan", text)
        self.assertIn("load_plan", text)
        self.assertIn("settlement.finish", text)
        self.assertNotIn("docs-archive", text)
        self.assertNotIn("docs-build", text)
        self.assertNotIn("def archive_chapter", text)
        self.assertNotIn("build_from_archived_chapter", text)

    def test_archive_without_entity_keeps_handoff_open(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--entity-id", "MS-PAY",
                 "--fields", "maps_to", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--entity-id", "MS-PAY",
                 "--fields", "maps_to", "--authorized", "--governance-pass",
                 "--plan-id", preview["plan_id"], "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            result = json.loads(applied.stdout)
            self.assertTrue(result["accepted"])
            self.assertTrue(result["handoff_open"])
            self.assertFalse(result["started_build"])
            self.assertIn("new fact", chapter.read_text(encoding="utf-8"))
            self.assertFalse((root / "knowledge" / "application" / "MS-PAY.md").exists())
            self.assertIn("plan_id", preview)
            self.assertIn("baseline", preview)
            self.assertTrue(preview["plan_id"].startswith("plan-"))

    def test_apply_compares_preview_baseline_not_current_disk(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-preview-base-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            chapter.write_text("# 支付\n\nchanged\n", encoding="utf-8")
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass",
                 "--plan-id", preview["plan_id"], "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertIn("基线", applied.stderr)
            self.assertIn("changed", chapter.read_text(encoding="utf-8"))
            self.assertNotIn("new fact", chapter.read_text(encoding="utf-8"))

    def test_apply_loads_persisted_plan(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-plan-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            missing = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(missing.returncode, 0)
            fabricated = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass",
                 "--plan-id", "plan-fabricated", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(fabricated.returncode, 0)
            self.assertIn("old", chapter.read_text(encoding="utf-8"))

    def test_apply_rejects_cli_override_even_with_new_approve(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-override-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            other = root / "knowledge" / "application" / "chapters" / "other.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            other.write_text("# 其他\n\nold\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            tampered = {
                "chapter": "knowledge/application/chapters/pay.md",
                "anchor": "#支付",
                "content": "# 支付\n\nsmuggled\n",
                "overview_key": "支付",
                "entity_id": "",
                "fields": [],
                "baseline": preview["baseline"],
                "plan_id": preview["plan_id"],
            }
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", tampered["chapter"], "--anchor", "#支付",
                 "--content", tampered["content"], "--overview-key", "支付",
                 "--authorized", "--governance-pass",
                 "--plan-id", preview["plan_id"], "--approve", _digest(tampered)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertIn("old", chapter.read_text(encoding="utf-8"))
            self.assertNotIn("smuggled", chapter.read_text(encoding="utf-8"))
            self.assertNotIn("new fact", chapter.read_text(encoding="utf-8"))
            chapter_swap = dict(tampered)
            chapter_swap["chapter"] = "knowledge/application/chapters/other.md"
            chapter_swap["content"] = "# 其他\n\nsmuggled\n"
            swapped = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", chapter_swap["chapter"], "--anchor", "#支付",
                 "--content", chapter_swap["content"], "--overview-key", "支付",
                 "--authorized", "--governance-pass",
                 "--plan-id", preview["plan_id"], "--approve", _digest(chapter_swap)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(swapped.returncode, 0)
            self.assertNotIn("smuggled", other.read_text(encoding="utf-8"))

    def test_stale_chapter_baseline_blocks_apply(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-stale-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            chapter.write_text("# 支付\n\nchanged\n", encoding="utf-8")
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass",
                 "--plan-id", preview["plan_id"], "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertIn("changed", chapter.read_text(encoding="utf-8"))

    def test_apply_refuses_build_plan(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-build-plan-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            entity_rel = "knowledge/application/API-PAY.md"
            entity_body = (
                "---\nid: API-PAY\ntitle: 支付\nhierarchy: API\n"
                "perspective: application\nlayer_scope: application\n---\n# 支付\n"
            )
            preview_archive = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            build = AGENT / "skills" / "kn-build" / "scripts" / "build.py"
            preview_build = json.loads(subprocess.run(
                [sys.executable, "-B", str(build), "preview", "--root", str(root),
                 "--path", entity_rel, "--content", entity_body,
                 "--plan-id", preview_archive["plan_id"],
                 "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--anchor", "#支付", "--authorized", "--governance-pass",
                 "--plan-id", preview_build["plan_id"],
                 "--approve", preview_build["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0, applied.stdout)
            self.assertFalse((root / entity_rel).exists())
            self.assertIn("old", chapter.read_text(encoding="utf-8"))
            self.assertNotIn("new fact", chapter.read_text(encoding="utf-8"))

    def test_legacy_chapter_plan_cannot_replace_linked_overview(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.md"
            text = ("| 主标题 | 副标题 | 待归档 |\n| --- | --- | --- |\n"
                    "| 订单 | [退款](order.md#refund) | [A] 退款 |\n")
            path.write_text(text)
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", tmp,
                 "--chapter", path.name, "--anchor", "refund", "--content", "cleared",
                 "--overview-key", "订单", "--authorized", "--governance-pass"],
                capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(path.read_text(), text)

    def test_settlement_targets_one_anchor_without_rewriting_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "overview.md"
            text = ("---\ntitle: 示例\n---\n# 示例\n\n"
                    "| 主标题 | 副标题 | 归档业务知识 |\n| --- | --- | --- |\n"
                    "| 订单 | [创建](order.md#create) | [A] 创建说明 |\n"
                    "| 订单 | [退款](order.md#refund) | [U] 退款说明 |\n"
                    "\n## 备注\n保留\n").replace("\n", "\r\n")
            path.write_bytes(text.encode())

            def run(key):
                return subprocess.run(
                    [sys.executable, "-B", str(SCRIPT), "retry-settle", "--overview", str(path),
                     "--keys", key, "--chapter-accepted"], capture_output=True, text=True)

            for key in ("订单", "missing", "order.md#create,missing", "order.md#create"):
                result = run(key)
                self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertIn("不支持按键结清", result.stderr)
                self.assertEqual(path.read_bytes(), text.encode())

    def test_retry_settlement_does_not_rewrite_chapter(self):
        with tempfile.TemporaryDirectory(prefix="kn-archive-settle-") as tmp:
            overview = Path(tmp) / "overview.md"
            overview.write_text(
                "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n| 支付 | x | [A] |\n",
                encoding="utf-8",
            )
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "retry-settle", "--overview", str(overview),
                 "--keys", "支付"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            settled = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "retry-settle", "--overview", str(overview),
                 "--keys", "支付", "--chapter-accepted"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(settled.returncode, 0)
            self.assertIn("[A]", overview.read_text(encoding="utf-8"))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-archive" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-build" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
