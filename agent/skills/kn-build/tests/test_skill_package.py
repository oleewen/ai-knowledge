"""docs-build package contract: entity write, retract/delete auth, no scan baseline."""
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
SCRIPT = ROOT / "scripts" / "build.py"

ENTITY = (
    "---\nid: API-PAY\ntitle: 支付\nhierarchy: API\n"
    "perspective: application\nlayer_scope: application\n---\n# 支付\n"
)


class KnBuildPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-build"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("不推进扫描基线", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_entity_write", text)
        self.assertIn("apply_entity_write", text)
        self.assertIn("load_plan", text)
        self.assertIn("retract_entity", text)
        self.assertIn("delete_entity", text)
        self.assertNotIn("unlink(", text)
        self.assertNotIn("docs-build", text)
        self.assertNotIn("validate-extraction.sh", text)
        self.assertNotIn("def preview_entity_write", text)

    def test_build_from_archived_chapter_and_keep_baseline(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nfact\n", encoding="utf-8")
            guide = root / "INDEX-GUIDE.md"
            guide.write_text(
                "# Guide\n\n<!-- sdx-indexing:indexing_finished_ms=77 -->\n\n"
                "## 三、知识视角\n\n### 3.2 实体导航\n\nold\n\n### 3.3 维护边界\n\nKEEP\n",
                encoding="utf-8",
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md", "--anchor", "#支付",
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--selected", "--authorized", "--conflicts-closed", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md", "--anchor", "#支付",
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--selected", "--authorized", "--conflicts-closed", "--governance-pass",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertTrue((root / "knowledge" / "application" / "API-PAY.md").is_file())
            self.assertIn("indexing_finished_ms=77", guide.read_text(encoding="utf-8"))
            self.assertIn("KEEP", guide.read_text(encoding="utf-8"))

    def test_delete_and_retract_need_own_authorization(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-auth-") as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(ENTITY, encoding="utf-8")
            retract = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "retract", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(retract.returncode, 0)
            delete = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "delete", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--dependencies-verified"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(delete.returncode, 0)
            self.assertTrue(entity.exists())
            self.assertEqual(entity.read_text(encoding="utf-8"), ENTITY)

    def test_authorized_retract_changes_entity_without_deleting(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-retract-") as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(ENTITY, encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "retract", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(entity.read_text(encoding="utf-8"), ENTITY)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "retract", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--retract-authorized"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            payload = json.loads(applied.stdout)
            self.assertTrue(payload["retracted"])
            self.assertFalse(payload.get("deleted", False))
            self.assertTrue(entity.is_file())
            self.assertNotEqual(entity.read_text(encoding="utf-8"), ENTITY)

    def test_unresolved_conflict_blocks_update(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-conflict-") as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(ENTITY, encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--existing", "--authorized"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(entity.read_text(encoding="utf-8"), ENTITY)
            omitted_flag = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--authorized"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(omitted_flag.returncode, 0)
            self.assertEqual(entity.read_text(encoding="utf-8"), ENTITY)

    def test_create_without_chapter_or_plan_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-source-") as tmp:
            root = Path(tmp)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--authorized", "--conflicts-closed"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((root / "knowledge" / "application" / "API-PAY.md").exists())

    def test_fabricated_plan_id_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-fake-plan-") as tmp:
            root = Path(tmp)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", "x", "--authorized", "--governance-pass"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((root / "knowledge" / "application" / "API-PAY.md").exists())
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", "plan-fabricated", "--authorized", "--governance-pass",
                 "--approve", "deadbeef"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertFalse((root / "knowledge" / "application" / "API-PAY.md").exists())

    def test_create_loads_verified_archive_plan(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-plan-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nfact\n", encoding="utf-8")
            archive = AGENT / "skills" / "kn-archive" / "scripts" / "archive.py"
            preview_archive = json.loads(subprocess.run(
                [sys.executable, "-B", str(archive), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nfact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            carriers = list(root.rglob(preview_archive["plan_id"] + ".json"))
            self.assertTrue(carriers, "archive preview must persist the shared plan carrier")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", preview_archive["plan_id"],
                 "--authorized", "--governance-pass"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertEqual(payload.get("source_plan_id"), preview_archive["plan_id"])
            self.assertTrue(str(payload.get("plan_id") or "").startswith("plan-"))
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", payload["plan_id"],
                 "--authorized", "--governance-pass",
                 "--approve", payload["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertTrue((root / "knowledge" / "application" / "API-PAY.md").is_file())

    def test_apply_after_archive_writes_entity(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-after-archive-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nold\n", encoding="utf-8")
            archive = AGENT / "skills" / "kn-archive" / "scripts" / "archive.py"
            preview_archive = json.loads(subprocess.run(
                [sys.executable, "-B", str(archive), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", preview_archive["plan_id"],
                 "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            archived = subprocess.run(
                [sys.executable, "-B", str(archive), "apply", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nnew fact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass",
                 "--plan-id", preview_archive["plan_id"],
                 "--approve", preview_archive["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(archived.returncode, 0, archived.stderr)
            self.assertIn("new fact", chapter.read_text(encoding="utf-8"))
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", preview["plan_id"],
                 "--authorized", "--governance-pass",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertTrue((root / "knowledge" / "application" / "API-PAY.md").is_file())
            self.assertIn("new fact", chapter.read_text(encoding="utf-8"))

    def test_apply_rejects_cli_override_even_with_new_approve(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-override-") as tmp:
            root = Path(tmp)
            chapter = root / "knowledge" / "application" / "chapters" / "pay.md"
            chapter.parent.mkdir(parents=True)
            chapter.write_text("# 支付\n\nfact\n", encoding="utf-8")
            archive = AGENT / "skills" / "kn-archive" / "scripts" / "archive.py"
            preview_archive = json.loads(subprocess.run(
                [sys.executable, "-B", str(archive), "preview", "--root", str(root),
                 "--chapter", "knowledge/application/chapters/pay.md",
                 "--anchor", "#支付", "--content", "# 支付\n\nfact\n",
                 "--overview-key", "支付", "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY,
                 "--plan-id", preview_archive["plan_id"],
                 "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            other = ENTITY.replace("API-PAY", "API-OTHER").replace("# 支付", "# 其他")
            tampered_preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-OTHER.md", "--content", other,
                 "--plan-id", preview_archive["plan_id"],
                 "--authorized", "--governance-pass"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--path", "knowledge/application/API-OTHER.md", "--content", other,
                 "--plan-id", preview["plan_id"],
                 "--authorized", "--governance-pass",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertFalse((root / "knowledge" / "application" / "API-OTHER.md").exists())
            self.assertFalse((root / "knowledge" / "application" / "API-PAY.md").exists())
            forged = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--path", "knowledge/application/API-OTHER.md", "--content", other,
                 "--plan-id", preview["plan_id"],
                 "--authorized", "--governance-pass",
                 "--approve", tampered_preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(forged.returncode, 0)
            self.assertFalse((root / "knowledge" / "application" / "API-OTHER.md").exists())

    def test_directed_update_reconfirms_gates_without_chapter(self):
        with tempfile.TemporaryDirectory(prefix="kn-build-direct-") as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "application" / "API-PAY.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(ENTITY, encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY + "\nextra\n",
                 "--authorized"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(entity.read_text(encoding="utf-8"), ENTITY)
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--path", "knowledge/application/API-PAY.md", "--content", ENTITY + "\nextra\n",
                 "--authorized", "--conflicts-closed", "--governance-pass"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertTrue(payload.get("existing"))
            self.assertIn("baseline", payload)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-build" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-ontology" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
