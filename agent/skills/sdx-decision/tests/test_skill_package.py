"""sdx-decision package: ADR ledger, approval and read-only query."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "decision.py"


class DecisionPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-decision"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("默认 Proposed", text)
        self.assertIn("只读查询不重建台账", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("approve_transition", text)
        self.assertIn("plan_context", text)
        self.assertIn("apply_context", text)
        self.assertNotIn("def approve_transition", text)
        self.assertNotIn("def rebuild_context", text)

    def test_query_does_not_rebuild_and_approval_needs_basis(self):
        with tempfile.TemporaryDirectory(prefix="sdx-decision-") as tmp:
            root = Path(tmp)
            adr = root / "ADR-001-topic.md"
            adr.write_text("## 状态\n- Proposed\n\n## 决策\n- Keep ledger derived\n", encoding="utf-8")
            query = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "query",
                 "--directory", str(root), "--library", "lib"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(query.returncode, 0, query.stderr)
            payload = json.loads(query.stdout)
            self.assertFalse(payload["writes"])
            self.assertFalse((root / "CONTEXT.md").exists())
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--directory", str(root), "--library", "lib"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertIn("diff", preview)
            self.assertFalse((root / "CONTEXT.md").exists())
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "approve",
                 "--directory", str(root), "--library", "lib",
                 "--adr", "ADR-001", "--target", "Accepted"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            approved = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "approve",
                 "--directory", str(root), "--library", "lib",
                 "--adr", "ADR-001", "--target", "Accepted",
                 "--approver", "reviewer", "--basis", "explicit confirmation",
                 "--approved-at", datetime.now(timezone.utc).isoformat()],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(approved.returncode, 0, approved.stderr)
            rebuilt = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "rebuild",
                 "--directory", str(root), "--library", "lib",
                 "--approve", preview["approval"],
                 "--approver", "reviewer", "--basis", "explicit confirmation",
                 "--approved-at", datetime.now(timezone.utc).isoformat()],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(rebuilt.returncode, 0)
            self.assertIn("明确批准", rebuilt.stderr)
            self.assertNotIn("审批须有依据", rebuilt.stderr)
            self.assertFalse((root / "CONTEXT.md").exists())

    def test_rebuild_requires_basis(self):
        with tempfile.TemporaryDirectory(prefix="sdx-decision-rebuild-") as tmp:
            root = Path(tmp)
            adr = root / "ADR-001-topic.md"
            adr.write_text("## 状态\n- Proposed\n\n## 决策\n- Keep ledger derived\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview",
                 "--directory", str(root), "--library", "lib"],
                check=True, capture_output=True, text=True,
            ).stdout)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "rebuild",
                 "--directory", str(root), "--library", "lib",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((root / "CONTEXT.md").exists())
            rebuilt = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "rebuild",
                 "--directory", str(root), "--library", "lib",
                 "--approve", preview["approval"],
                 "--approver", "reviewer", "--basis", "explicit confirmation",
                 "--approved-at", datetime.now(timezone.utc).isoformat()],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(rebuilt.returncode, 0, rebuilt.stderr)
            payload = json.loads(rebuilt.stdout)
            self.assertTrue(payload["writes"])
            self.assertTrue((root / "CONTEXT.md").is_file())

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "sdx-decision" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "sdx-analysis" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
