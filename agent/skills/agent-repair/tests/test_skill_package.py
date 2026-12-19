"""agent-repair package contract and version-preserving restore."""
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
SCRIPT = ROOT / "scripts" / "repair.py"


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


class AgentRepairPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-repair"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("不换版本", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertNotIn("def build_install_plan", text)

    def test_repair_restores_missing_file_without_upgrade(self):
        with tempfile.TemporaryDirectory(prefix="agent-repair-") as tmp:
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
            target = store / "modules" / "a" / "src" / "mod.py"
            target.unlink()
            plan = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source", str(catalog),
                 "--store", str(store), "--packages", "a", "--approve", plan["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")
            version = yaml.safe_load((store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
            self.assertEqual(version, "2026.12.19.1")

    def test_repair_refuses_when_catalog_moved(self):
        with tempfile.TemporaryDirectory(prefix="agent-repair-moved-") as tmp:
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
            target = store / "modules" / "a" / "src" / "mod.py"
            target.unlink()
            (catalog / "a" / "manifest.yaml").write_text(
                _manifest("a", "2026.12.19.2", {"b": ">=2026.12.19.1,<2027.01.01.1"}), encoding="utf-8")
            (catalog / "a" / "src" / "mod.py").write_text("VALUE = 2\n", encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse(target.exists())
            version = yaml.safe_load((store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
            self.assertEqual(version, "2026.12.19.1")

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "agent-repair" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "agent-upgrade" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
