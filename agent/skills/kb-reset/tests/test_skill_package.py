"""kb-reset package contract and protected reset."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "reset.py"
INSTALL = AGENT / "skills" / "kb-install" / "scripts" / "install.py"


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


class KbResetPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kb-reset"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("保留受保护内容", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_reset_library", text)
        self.assertIn("reset_library", text)
        self.assertNotIn("docs-install.sh", text)

    def _init(self, target: Path, source: Path, home: Path) -> None:
        publish(source)
        preview = json.loads(subprocess.run(
            [sys.executable, "-B", str(INSTALL), "preview", "--target", str(target),
             "--identity", "lib-1", "--layer", "application", "--source", str(source),
             "--repo-dir", target.name, "--doc-dir", "docs", "--agent-root", str(home),
             "--agent-dir", ".agents"],
            check=True, capture_output=True, text=True,
        ).stdout)
        subprocess.run(
            [sys.executable, "-B", str(INSTALL), "apply", "--target", str(target),
             "--identity", "lib-1", "--layer", "application", "--source", str(source),
             "--repo-dir", target.name, "--doc-dir", "docs", "--agent-root", str(home),
             "--agent-dir", ".agents", "--approve", preview["approval"]],
            check=True, capture_output=True, text=True,
        )

    def _instance(self, root):
        source = root / "meta"
        layer = source / "application"
        layer.mkdir(parents=True)
        (layer / "DESIGN.md").write_text("version: 2026.1228.1\n")
        target = root / "repo"
        self._init(target, source, root / "home")
        return source, target

    def test_structure_reset_requires_exact_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = self._instance(Path(tmp))
            cfg = target / ".docsconfig"
            original = cfg.read_text()
            commit = original.split("BASELINE_COMMIT=")[1].strip()
            for invalid in (original.replace(commit, ""), original.replace(commit, commit[:8]),
                            original.replace(str(source.resolve()), ".")):
                with self.subTest(config=invalid):
                    cfg.write_text(invalid)
                    result = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), "preview", "--target", str(target),
                         "--level", "structure"], capture_output=True, cwd=source)
                    self.assertNotEqual(result.returncode, 0)

    def test_structure_reset_allows_next_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = self._instance(Path(tmp))
            cmd = [sys.executable, "-B", str(SCRIPT)]
            args = ["--target", str(target), "--level", "structure"]
            plan = json.loads(subprocess.check_output(cmd + ["preview", *args]))
            subprocess.check_output(cmd + ["apply", *args, "--approve", plan["approval"]])
            for design in source.glob("*/DESIGN.md"):
                design.write_text("version: 2026.1228.2\n")
            subprocess.run(["git", "-C", str(source), "-c", "user.name=test",
                            "-c", "user.email=test@example.invalid", "commit", "-qam",
                            "docs-publish: version 2026.1228.2"], check=True)
            upgrade = AGENT / "skills/kb-upgrade/scripts/upgrade.py"
            result = subprocess.run(
                [sys.executable, "-B", str(upgrade), "preview", "--library", str(target),
                 "--source", str(source), "--version", "2026.1228.2", "--mode", "incremental"],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["baseline_version"], "2026.1228.1")

    def test_generated_reset_keeps_protected_content(self):
        with tempfile.TemporaryDirectory(prefix="kb-reset-") as tmp:
            root = Path(tmp)
            source = root / "meta"
            layer = source / "application"
            (layer / "knowledge").mkdir(parents=True)
            (layer / "DESIGN.md").write_text("---\nversion: 2026.1228.1\n---\n# Reset template\n", encoding="utf-8")
            (layer / "README.md").write_text("# Reset README template\n", encoding="utf-8")
            (layer / "knowledge" / "EXAMPLE.md").write_text("# Example\n", encoding="utf-8")
            target = root / "repo"
            self._init(target, source, root / "home")
            doc = target / "docs"
            (doc / "knowledge" / "BODY.md").write_text("keep-body\n", encoding="utf-8")
            (doc / "INDEX-GUIDE.md").write_text("generated\n", encoding="utf-8")
            (doc / "knowledge-links.yaml").write_text("links: []\n# fed\n", encoding="utf-8")
            plan = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--target", str(target),
                 "--level", "generated"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--target", str(target),
                 "--level", "generated", "--approve", plan["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual((doc / "INDEX-GUIDE.md").read_bytes(), b"generated\n")
            self.assertEqual((doc / "knowledge" / "BODY.md").read_text(encoding="utf-8"), "keep-body\n")
            self.assertIn("LIBRARY_ID=lib-1", (target / ".docsconfig").read_text(encoding="utf-8"))
            self.assertIn("# fed", (doc / "knowledge-links.yaml").read_text(encoding="utf-8"))

    def test_full_reset_refuses_preview_and_apply_without_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, target = self._instance(Path(tmp))
            backup = Path(tmp) / "backup"

            def snapshot():
                return {p: (p.stat().st_mtime_ns, p.read_bytes())
                        for p in target.rglob("*") if p.is_file()}

            before = snapshot()
            for action in ("preview", "apply"):
                result = subprocess.run(
                    [sys.executable, "-B", str(SCRIPT), action, "--target", str(target),
                     "--level", "full", "--approve", "old", "--backup", str(backup),
                     "--overwrite"], capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("full", result.stderr)
                self.assertEqual(snapshot(), before)
                self.assertFalse(backup.exists())

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-reset" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-install" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
