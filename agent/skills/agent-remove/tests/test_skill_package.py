"""agent-remove package contract and shared dependency retention."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "remove.py"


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


class AgentRemovePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-remove"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("共享", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertNotIn("def preview", text)

    def test_remove_keeps_shared_dependency(self):
        with tempfile.TemporaryDirectory(prefix="agent-remove-") as tmp:
            catalog = Path(tmp) / "catalog"
            store = Path(tmp) / "store"
            catalog.mkdir()
            store.mkdir()
            packages = (
                ("b", None),
                ("a", {"b": ">=2026.12.19.1,<2027.01.01.1"}),
                ("c", {"b": ">=2026.12.19.1,<2027.01.01.1"}),
            )
            for name, deps in packages:
                root = catalog / name
                (root / "src").mkdir(parents=True)
                (root / "manifest.yaml").write_text(_manifest(name, deps=deps), encoding="utf-8")
                (root / "src" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
            install = AGENT / "skills" / "agent-install" / "scripts" / "install.py"
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(install), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a,c"],
                check=True, capture_output=True, text=True,
            ).stdout)
            subprocess.run(
                [sys.executable, "-B", str(install), "apply", "--source", str(catalog),
                 "--store", str(store), "--packages", "a,c", "--approve", preview["approval"]],
                check=True, capture_output=True, text=True,
            )
            plan = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual(plan["removed"], ["a"])
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source", str(catalog),
                 "--store", str(store), "--packages", "a", "--approve", plan["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertFalse((store / "modules" / "a").exists())
            self.assertTrue((store / "modules" / "b").is_dir())
            self.assertTrue((store / "modules" / "c").is_dir())

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "agent-remove" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "agent-repair" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
