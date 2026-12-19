"""agent-upgrade package contract and split source orchestration."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "upgrade.py"


def _manifest(name: str, version: str = "2026.12.19.1", deps: dict[str, str] | None = None) -> str:
    lines = [
        "schema_version: 1",
        "kind: module",
        f"name: {name}",
        f'version: "{version}"',
        "dependencies:" if deps else "dependencies: {}",
    ]
    if deps:
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines += [
        "exports:",
        "  api: src/mod.py",
        "distribution:",
        "  include: [manifest.yaml, src/mod.py]",
        "  dev: []",
    ]
    return "\n".join(lines) + "\n"


class AgentUpgradePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-upgrade"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("第三方", text)
        self.assertIn("agent-install", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertIn("delegate_external", text)
        self.assertNotIn("def upgrade_plan", text)
        self.assertNotIn("def selective_plan", text)
        self.assertNotIn("delegate-fail", text)
        self.assertNotIn("delegate_fail", text)

    def test_repo_upgrade_changes_selected_version(self):
        with tempfile.TemporaryDirectory(prefix="agent-upgrade-") as tmp:
            catalog = Path(tmp) / "catalog"
            store = Path(tmp) / "store"
            catalog.mkdir()
            store.mkdir()
            for name, deps in (("b", None), ("a", {"b": ">=2026.12.19.1,<2027.01.01.1"})):
                root = catalog / name
                (root / "src").mkdir(parents=True)
                (root / "manifest.yaml").write_text(_manifest(name, deps=deps), encoding="utf-8")
                (root / "src" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
            install = AGENT / "skills" / "agent-install" / "scripts" / "install.py"
            preview = subprocess.run(
                [sys.executable, "-B", str(install), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=True, capture_output=True, text=True,
            )
            payload = json.loads(preview.stdout)
            subprocess.run(
                [sys.executable, "-B", str(install), "apply", "--source", str(catalog),
                 "--store", str(store), "--packages", "a", "--approve", payload["approval"]],
                check=True, capture_output=True, text=True,
            )
            (catalog / "a" / "manifest.yaml").write_text(
                _manifest("a", "2026.12.19.2", {"b": ">=2026.12.19.1,<2027.01.01.1"}), encoding="utf-8")
            (catalog / "a" / "src" / "mod.py").write_text("VALUE = 2\n", encoding="utf-8")
            upgrade = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source-kind", "repo",
                 "--source", str(catalog), "--store", str(store), "--packages", "a"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
            plan = json.loads(upgrade.stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source-kind", "repo",
                 "--source", str(catalog), "--store", str(store), "--packages", "a",
                 "--approve", plan["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            version = yaml.safe_load((store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
            self.assertEqual(version, "2026.12.19.2")

    def _write_cli(self, directory: Path, name: str, body: str) -> Path:
        path = directory / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def test_third_party_apply_succeeds_after_authorization(self):
        with tempfile.TemporaryDirectory(prefix="agent-upgrade-cli-") as tmp:
            cli = self._write_cli(
                Path(tmp),
                "ok-cli",
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "print(json.dumps({'lock': 'updated', 'packages': sys.argv[1:]}))\n",
            )
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source-kind", "third-party",
                 "--packages", "demo"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source-kind", "third-party",
                 "--packages", "demo", "--approve", payload["approval"], "--cli", str(cli)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            result = json.loads(applied.stdout)
            self.assertEqual(result["status"], "completed")
            self.assertTrue(result["written"])
            self.assertEqual(result["result"]["packages"], ["demo"])

    def test_third_party_failure_stops_write(self):
        with tempfile.TemporaryDirectory(prefix="agent-upgrade-fail-") as tmp:
            cli = self._write_cli(
                Path(tmp),
                "fail-cli",
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "sys.stderr.write('第三方委托失败\\n')\n"
                "raise SystemExit(2)\n",
            )
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source-kind", "third-party",
                 "--packages", "demo"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["source_kind"], "third-party")
            self.assertFalse(payload.get("written", False))
            failed = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source-kind", "third-party",
                 "--packages", "demo", "--approve", payload["approval"], "--cli", str(cli)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(failed.returncode, 0)
            stopped = json.loads(failed.stdout)
            self.assertEqual(stopped["status"], "stopped")
            self.assertFalse(stopped["written"])

    def test_third_party_failure_keeps_repo_upgrade(self):
        with tempfile.TemporaryDirectory(prefix="agent-upgrade-split-") as tmp:
            catalog = Path(tmp) / "catalog"
            store = Path(tmp) / "store"
            catalog.mkdir()
            store.mkdir()
            for name, deps in (("b", None), ("a", {"b": ">=2026.12.19.1,<2027.01.01.1"})):
                root = catalog / name
                (root / "src").mkdir(parents=True)
                (root / "manifest.yaml").write_text(_manifest(name, deps=deps), encoding="utf-8")
                (root / "src" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
            install = AGENT / "skills" / "agent-install" / "scripts" / "install.py"
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(install), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=True, capture_output=True, text=True,
            ).stdout)
            subprocess.run(
                [sys.executable, "-B", str(install), "apply", "--source", str(catalog),
                 "--store", str(store), "--packages", "a", "--approve", preview["approval"]],
                check=True, capture_output=True, text=True,
            )
            (catalog / "a" / "manifest.yaml").write_text(
                _manifest("a", "2026.12.19.2", {"b": ">=2026.12.19.1,<2027.01.01.1"}), encoding="utf-8")
            (catalog / "a" / "src" / "mod.py").write_text("VALUE = 2\n", encoding="utf-8")
            plan = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source-kind", "repo",
                 "--source", str(catalog), "--store", str(store), "--packages", "a"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source-kind", "repo",
                 "--source", str(catalog), "--store", str(store), "--packages", "a",
                 "--approve", plan["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            cli = self._write_cli(
                Path(tmp),
                "fail-cli",
                "#!/usr/bin/env python3\n"
                "raise SystemExit(2)\n",
            )
            third = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source-kind", "third-party",
                 "--packages", "demo"],
                check=True, capture_output=True, text=True,
            )
            failed = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source-kind", "third-party",
                 "--packages", "demo", "--approve", json.loads(third.stdout)["approval"],
                 "--cli", str(cli)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(failed.returncode, 0)
            version = yaml.safe_load((store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
            self.assertEqual(version, "2026.12.19.2")
            self.assertEqual((store / "modules" / "a" / "src" / "mod.py").read_text(encoding="utf-8"), "VALUE = 2\n")

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "agent-upgrade" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "agent-install" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
