"""kb-publish package contract and four-layer publish points."""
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
LAYERS = ("application", "system", "business", "enterprise")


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
        self.assertIn("docs-publish: version yyyy.MMdd.N", text)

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
            def run(action, *args, fail=False):
                result = subprocess.run(
                    [sys.executable, "-B", str(SCRIPT), action, "--root", str(root), *args],
                    capture_output=True, text=True)
                if fail:
                    self.assertNotEqual(result.returncode, 0)
                    return
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)

            _git(root, "commit", "--allow-empty", "-qm", "docs-publish: version 2026.12.01")
            old = _git(root, "rev-parse", "HEAD")
            run("preview", "--version", "2026.1228.2", fail=True)
            run("preview", "--version", "2026.0230.1", fail=True)
            for version in ("2026.1228.1", "2026.1228.2", "2026.1229.1"):
                plan = run("preview", "--version", version)
                result = run("apply", "--version", version, "--approve", plan["approval"])
                self.assertEqual(_git(root, "log", "-1", "--format=%s"), f"docs-publish: version {version}")
                self.assertEqual(_git(root, "status", "--porcelain"), "")
                for layer in LAYERS:
                    self.assertIn(f"version: {version}", (root / layer / "DESIGN.md").read_text())
                selected = run("select", "--version", version)
                self.assertEqual(selected["commit"], result["commit"])
                run("preview", "--version", version, fail=True)
            self.assertEqual(len(run("list")), 3)
            sys.path.insert(0, str(AGENT))
            from modules.core.foundation.agent.resources import resolve_export
            version_sh = resolve_export(AGENT, "core/foundation/scripts/lib", "version")
            previous = subprocess.check_output(
                ["bash", "-eu", "-c", 'source "$1"; version_previous_commit_sha "$2" 2026.1229.1',
                 "_", str(version_sh), str(root)], text=True)
            self.assertEqual(previous.strip(), _git(root, "rev-parse", "HEAD~1"))
            self.assertEqual(_git(root, "rev-parse", "HEAD~3"), old)
            run("select", "--version", "2026.12.01", fail=True)
            (root / "business/DESIGN.md").write_text("version: 2026.1229.2\n")
            _git(root, "commit", "-qam", "docs-publish: version 2026.1229.2")
            run("list", fail=True)

    def test_apply_refuses_current_meta_worktree(self):
        library_py = AGENT / "modules" / "knowledge" / "distribution" / "publishing.py"
        source = library_py.read_text(encoding="utf-8")
        self.assertNotIn("/Users/only/workspaces/ai-knowledge", source)
        module_root = Path(subprocess.run(
            ["git", "-C", str(AGENT), "rev-parse", "--show-toplevel"],
            check=True, capture_output=True, text=True,
        ).stdout.strip())
        snapshots = {
            layer: (module_root / layer / "DESIGN.md").read_bytes()
            for layer in LAYERS
        }
        head_before = _git(module_root, "rev-parse", "HEAD")
        status_before = _git(module_root, "status", "--porcelain")
        applied = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "apply", "--root", str(module_root),
             "--source", str(module_root), "--version", "2026.1228.1", "--approve", "invalid"],
            check=False, capture_output=True, text=True,
        )
        self.assertNotEqual(applied.returncode, 0)
        self.assertIn("工作树", applied.stderr)
        self.assertEqual(_git(module_root, "rev-parse", "HEAD"), head_before)
        self.assertEqual(_git(module_root, "status", "--porcelain"), status_before)
        for layer in LAYERS:
            self.assertEqual(
                (module_root / layer / "DESIGN.md").read_bytes(), snapshots[layer])

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-publish" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-upgrade" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
