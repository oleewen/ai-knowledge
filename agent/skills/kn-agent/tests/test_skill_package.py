"""docs-agent package contract: consume landed index, maintain README/AGENTS separately."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "agent.py"


class KnAgentPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-agent"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("缺索引时交接", text)
        self.assertIn("不代写索引", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("locate_published_index", text)
        self.assertIn("preview_entry_maintenance", text)
        self.assertNotIn("docs-agent", text)
        self.assertNotIn("validate-guide.sh", text)
        self.assertNotIn("def locate_published_index", text)

    def test_missing_index_hands_off_without_writing(self):
        with tempfile.TemporaryDirectory(prefix="kn-agent-") as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Old\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root), "--output", "readme"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("kn-index", result.stderr + result.stdout)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# Old\n")
            self.assertFalse((root / "INDEX-GUIDE.md").exists())

    def test_preview_then_apply_readme_only(self):
        with tempfile.TemporaryDirectory(prefix="kn-agent-write-") as tmp:
            root = Path(tmp)
            (root / "INDEX-GUIDE.md").write_text("# Guide\n", encoding="utf-8")
            (root / "README.md").write_text("# Old\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("# Agents old\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root), "--output", "readme"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertFalse(preview.get("writes", True))
            self.assertIn("approval", preview)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root), "--output", "readme",
                 "--content", "# New README\n", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# New README\n")
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# Agents old\n")
            self.assertEqual((root / "INDEX-GUIDE.md").read_text(encoding="utf-8"), "# Guide\n")

    def test_both_mode_writes_readme_and_agents_separately(self):
        with tempfile.TemporaryDirectory(prefix="kn-agent-both-") as tmp:
            root = Path(tmp)
            (root / "INDEX-GUIDE.md").write_text("# Guide\n", encoding="utf-8")
            (root / "README.md").write_text("# Old\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("# Agents old\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root), "--output", "both"],
                check=True, capture_output=True, text=True,
            ).stdout)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root), "--output", "both",
                 "--content", "# Same\n", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root), "--output", "both",
                 "--readme-content", "# New README\n", "--agents-content", "# New AGENTS\n",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual((root / "README.md").read_text(encoding="utf-8"), "# New README\n")
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# New AGENTS\n")

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-agent" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-index" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
