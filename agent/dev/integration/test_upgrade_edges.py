"""跨技能升级交接与失败回退。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from modules.core.foundation.agent.resources import resolve_export
from support import bash5

AGENT = Path(__file__).resolve().parents[2]


class UpgradeEdgesTests(unittest.TestCase):
    def test_structure_reset_allows_next_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "meta"
            target = root / "repo"
            source.mkdir()

            def git(*args):
                subprocess.run(["git", "-C", str(source), "-c", "user.name=test",
                                "-c", "user.email=test@example.invalid", *args], check=True)

            def publish(version, *extra):
                for name in ("application", "system", "enterprise", "business"):
                    layer = source / name
                    layer.mkdir(exist_ok=True)
                    (layer / "DESIGN.md").write_text(f"version: {version}\n")
                git("add", ".")
                git("commit", "-qm", f"docs-publish: version {version}", *extra)

            def apply(skill, *args):
                cmd = [sys.executable, "-B", str(resolve_export(AGENT, skill, "cli"))]
                options = ["--target", str(target), *args]
                plan = json.loads(subprocess.check_output(cmd + ["preview", *options]))
                subprocess.check_output(cmd + ["apply", *options, "--approve", plan["approval"]])

            git("init", "-q")
            publish("2026.1228.1", "-m", "KB-Cutover: 1")
            apply("kb-install", "--identity", "lib-1", "--layer", "application",
                  "--source", str(source), "--repo-dir", target.name, "--doc-dir", "docs",
                  "--agent-root", str(root / "home"), "--agent-dir", ".agents")
            apply("kb-reset", "--level", "structure")
            publish("2026.1228.2")
            upgrade = resolve_export(AGENT, "kb-upgrade", "cli")
            result = subprocess.run(
                [sys.executable, "-B", str(upgrade), "preview", "--library", str(target),
                 "--source", str(source), "--version", "2026.1228.2", "--mode", "incremental"],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["baseline_version"], "2026.1228.1")

    def test_installed_upgrade_rolls_back_both_modules(self):
        script = Path(__file__).parent / "fixtures/installed_upgrade.sh"
        subprocess.run([bash5(), str(script)], check=True,
                       env=dict(os.environ, TEST_PYTHON=sys.executable))
