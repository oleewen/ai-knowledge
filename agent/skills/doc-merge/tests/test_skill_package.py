"""docs-merge package contract: adopt-only write, source read-only, no new target."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "merge.py"


class DocMergePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "doc-merge"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("不新建目标", text)
        self.assertIn("源只读", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_document_merge", text)
        self.assertIn("apply_document_merge", text)
        self.assertNotIn("docs-merge", text)
        self.assertNotIn("def preview_document_merge", text)
        self.assertNotIn("def chunk_document", text)

    def test_missing_target_does_not_create(self):
        with tempfile.TemporaryDirectory(prefix="doc-merge-missing-") as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "missing.md"
            source.write_text("## Payment\n\nNew fact.\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("不新建", result.stderr + result.stdout)
            self.assertFalse(target.exists())
            self.assertEqual(source.read_text(encoding="utf-8"), "## Payment\n\nNew fact.\n")

    def test_apply_writes_only_adopted_items(self):
        with tempfile.TemporaryDirectory(prefix="doc-merge-apply-") as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "guide.md"
            source_text = "## Payment\n\nNew fact.\n\n## Skipme\n\nShould not appear.\n"
            target_text = "# Guide\n\n## Payment\n\nOld fact.\n\n## Keep\n\nKEEP\n"
            source.write_text(source_text, encoding="utf-8")
            target.write_text(target_text, encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt,1:skip"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertFalse(preview.get("writes", True))
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt,1:skip",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), target_text)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt,1:skip",
                 "--authorized", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            written = target.read_text(encoding="utf-8")
            self.assertIn("New fact.", written)
            self.assertNotIn("Should not appear.", written)
            self.assertIn("KEEP", written)
            self.assertEqual(source.read_text(encoding="utf-8"), source_text)

    def test_baseline_change_blocks_write(self):
        with tempfile.TemporaryDirectory(prefix="doc-merge-baseline-") as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "guide.md"
            source.write_text("## Payment\n\nNew fact.\n", encoding="utf-8")
            target.write_text("# Guide\n\n## Payment\n\nOld fact.\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt"],
                check=True, capture_output=True, text=True,
            ).stdout)
            target.write_text("# Guide\n\n## Payment\n\nChanged concurrently.\n", encoding="utf-8")
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt",
                 "--authorized", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(applied.returncode, 0)
            self.assertIn("Changed concurrently.", target.read_text(encoding="utf-8"))

    def test_managed_target_requires_governance(self):
        with tempfile.TemporaryDirectory(prefix="doc-merge-managed-") as tmp:
            root = Path(tmp)
            source = root / "source.md"
            target = root / "knowledge" / "chapter.md"
            target.parent.mkdir()
            source_text = "## Payment\n\nNew fact.\n"
            original = "# Chapter\n\n## Payment\n\nOld fact.\n"
            source.write_text(source_text, encoding="utf-8")
            target.write_text(original, encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt"],
                check=True, capture_output=True, text=True,
            ).stdout)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt",
                 "--authorized", "--governance-pass", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            failed_gate = root / "gate-fail.json"
            failed_gate.write_text(json.dumps({
                "result": "CONFLICT",
                "reason": "存在未闭合冲突",
                "scan_scope": {"HARD": ["knowledge"], "SEMANTIC": ["knowledge"], "POSSIBLE": []},
                "conflicts": [{"level": "SEMANTIC", "status": "OPEN", "item": "payment"}],
                "write_authorization": "merge-1",
                "source_snapshots": [{"path": "source.md", "sha256": "a"}],
                "target_snapshots": [{"path": "knowledge/chapter.md", "sha256": "b"}],
            }), encoding="utf-8")
            blocked = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt",
                 "--authorized", "--gate-record", str(failed_gate),
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            forged_gate = root / "gate-forged.json"
            forged_gate.write_text(json.dumps({
                "result": "PASS",
                "reason": "冲突已闭合且快照与授权有效",
                "scan_scope": {"HARD": ["knowledge"], "SEMANTIC": ["knowledge"], "POSSIBLE": ["knowledge"]},
                "conflicts": [],
                "write_authorization": "merge-1",
                "source_snapshots": [{"path": "source.md", "sha256": "a"}],
                "target_snapshots": [{"path": "knowledge/chapter.md", "sha256": "b"}],
            }), encoding="utf-8")
            forged = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt",
                 "--authorized", "--gate-record", str(forged_gate),
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(forged.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            import hashlib
            passed_gate = root / "gate-pass.json"
            passed_gate.write_text(json.dumps({
                "result": "PASS",
                "reason": "冲突已闭合且快照与授权有效",
                "scan_scope": {"HARD": ["knowledge"], "SEMANTIC": ["knowledge"], "POSSIBLE": ["knowledge"]},
                "conflicts": [],
                "write_authorization": "merge-1",
                "source_snapshots": [{
                    "path": "source.md",
                    "sha256": hashlib.sha256(source_text.encode()).hexdigest(),
                }],
                "target_snapshots": [{
                    "path": "knowledge/chapter.md",
                    "sha256": hashlib.sha256(original.encode()).hexdigest(),
                }],
            }), encoding="utf-8")
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply",
                 "--source", str(source), "--target", str(target),
                 "--resolutions", "0:adopt",
                 "--authorized", "--gate-record", str(passed_gate),
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertIn("New fact.", target.read_text(encoding="utf-8"))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "doc-merge" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "doc-simplify" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
