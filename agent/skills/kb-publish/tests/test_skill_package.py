"""docs-publish package contract and four-layer publish points."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "publish.py"
LAYERS = ("application", "system", "solution", "company")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()


class KbPublishPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kb-publish"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("docs-publish: version yyyy.MM.dd", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_publish_library", text)
        self.assertIn("select_library_publish_point", text)
        self.assertNotIn("docs-publish.sh", text)

    def test_same_day_points_and_four_layer_write(self):
        with tempfile.TemporaryDirectory(prefix="kb-publish-") as tmp:
            root = Path(tmp) / "meta"
            root.mkdir()
            for layer in LAYERS:
                (root / layer).mkdir()
                (root / layer / "DESIGN.md").write_text(
                    f"---\nversion: 2026.12.01\n---\n# {layer}\n", encoding="utf-8")
            _git(root, "init", "-q", "-b", "main")
            _git(root, "config", "user.email", "t@example.com")
            _git(root, "config", "user.name", "t")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "docs-publish: version 2026.12.01")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--root", str(root),
                 "--source", str(root), "--version", "2026.12.19"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual(preview["marker"], "docs-publish: version 2026.12.19")
            subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(root),
                 "--source", str(root), "--version", "2026.12.19", "--approve", preview["approval"]],
                check=True, capture_output=True, text=True,
            )
            for layer in LAYERS:
                self.assertIn("version: 2026.12.19", (root / layer / "DESIGN.md").read_text(encoding="utf-8"))
            first = _git(root, "rev-parse", "HEAD")
            self.assertEqual(_git(root, "log", "-1", "--format=%s"), "docs-publish: version 2026.12.19")
            self.assertEqual(_git(root, "status", "--porcelain"), "")
            (root / "company" / "NOTE.md").write_text("again\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "docs-publish: version 2026.12.19")
            listed = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "list", "--source", str(root)],
                check=True, capture_output=True, text=True,
            ).stdout)
            same_day = [item for item in listed if item["version"] == "2026.12.19"]
            self.assertEqual(len({item["commit"] for item in same_day}), 2)
            selected = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "select", "--source", str(root),
                 "--version", "2026.12.19", "--commit", first],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual(selected["commit"], first)
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "select", "--source", str(root),
                 "--version", "2026.12.19"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("确认", refused.stderr)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-publish" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-upgrade" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
