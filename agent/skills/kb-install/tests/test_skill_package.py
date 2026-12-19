"""docs-install package contract and empty-target initialize."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "install.py"


class KbInstallPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kb-install"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("拒绝重置非空目标", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_initialize_library", text)
        self.assertIn("initialize_library", text)
        self.assertNotIn("docs-install.sh", text)
        self.assertNotIn("def preview_initialize_library", text)

    def test_initialize_and_refuse_non_empty(self):
        with tempfile.TemporaryDirectory(prefix="kb-install-") as tmp:
            root = Path(tmp)
            source = root / "meta"
            layer = source / "application"
            (layer / "knowledge").mkdir(parents=True)
            (layer / "DESIGN.md").write_text("---\nversion: 2026.12.19\n---\n# App template\n", encoding="utf-8")
            (layer / "README.md").write_text("# App README template\n", encoding="utf-8")
            target = root / "repo"
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--target", str(target),
                 "--identity", "lib-1", "--layer", "application", "--source", str(source),
                 "--repo-dir", "repo", "--doc-dir", "docs", "--agent-root", str(root / "home"),
                 "--agent-dir", ".agents"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--target", str(target),
                 "--identity", "lib-1", "--layer", "application", "--source", str(source),
                 "--repo-dir", "repo", "--doc-dir", "docs", "--agent-root", str(root / "home"),
                 "--agent-dir", ".agents", "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertIn("LIBRARY_ID=lib-1", (target / ".docsconfig").read_text(encoding="utf-8"))
            self.assertEqual((target / "docs" / "README.md").read_text(encoding="utf-8"), "# App README template\n")
            self.assertIn("App template", (target / "docs" / "DESIGN.md").read_text(encoding="utf-8"))
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--target", str(target),
                 "--identity", "lib-1", "--layer", "application", "--source", str(source),
                 "--repo-dir", "repo", "--doc-dir", "docs", "--agent-root", str(root / "home"),
                 "--agent-dir", ".agents"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("非空", refused.stderr)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-install" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-reset" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
