"""kb-install package contract and empty-target initialize."""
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


def publish(source):
    for name in ("system", "enterprise", "business"):
        (source / name).mkdir()
        (source / name / "DESIGN.md").write_text("version: 2026.1228.1\n")
    def git(*args):
        subprocess.run(["git", "-C", str(source), "-c", "user.name=test",
                        "-c", "user.email=test@example.invalid", *args], check=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "docs-publish: version 2026.1228.1", "-m", "KB-Cutover: 1")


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
            (layer / "DESIGN.md").write_text("---\nversion: 2026.1228.1\n---\n# App template\n", encoding="utf-8")
            (layer / "README.md").write_text("# App README template\n", encoding="utf-8")
            publish(source)
            (layer / "README.md").write_text("unpublished")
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
            self.assertIn("BASELINE_VERSION=2026.1228.1", (target / ".docsconfig").read_text())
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

    def test_seed_only_empty_docs_and_pin_the_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "meta"
            layer = source / "application"
            layer.mkdir(parents=True)
            (layer / "DESIGN.md").write_text("version: 2026.1228.1\n")
            publish(source)
            repo = root / "consumer"
            repo.mkdir()
            lock = repo / "manifest.lock"
            lock.write_text("keep")
            cmd = [sys.executable, "-B", str(SCRIPT)]
            args = ["--target", str(repo), "--identity", "lib", "--layer", "application",
                    "--source", str(source), "--repo-dir", repo.name, "--agent-root", str(root), "--seed"]
            plan = json.loads(subprocess.check_output(cmd + ["preview", *args]))
            self.assertFalse((repo / "docs").exists())
            subprocess.check_output(cmd + ["apply", *args, "--approve", plan["approval"]])
            self.assertEqual(lock.read_text(), "keep")
            self.assertIn(plan["commit"], (repo / ".docsconfig").read_text())
            self.assertNotEqual(subprocess.run(cmd + ["preview", *args], capture_output=True).returncode, 0)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-install" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-reset" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
