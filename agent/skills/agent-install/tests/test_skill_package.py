"""agent-install package contract and thin install orchestration."""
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
SCRIPT = ROOT / "scripts" / "install.py"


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


class AgentInstallPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-install"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("agent-upgrade", text)
        self.assertIn("agent-repair", text)
        self.assertNotIn("skill-upgrade", text)

    def test_shell_rebuilds_partial_state_without_rebinding_retained_sources(self):
        sys.path[:0] = [str(AGENT), str(SCRIPT.parent)]
        self.addCleanup(sys.path.__delitem__, slice(0, 2))
        import install_records
        from modules.platform.distribution import installation as api

        with tempfile.TemporaryDirectory() as tmp:
            store, catalog = Path(tmp) / "store", Path(tmp) / "source"
            for name in ("old", "new", "dep"):
                deps = {"dep": ">=2026.12.19.1,<2027.01.01.1"} if name == "new" else None
                for base in (catalog, store):
                    path = base / "modules" / name
                    (path / "src").mkdir(parents=True)
                    (path / "src/mod.py").write_text("VALUE = 1")
                    (path / "manifest.yaml").write_text(_manifest(name, deps=deps))
            legacy = api.build_install_plan(catalog, ["old", "new"], target=str(Path(tmp) / "ide"))
            api.write_ownership(store, legacy)
            (store / "manifest.lock").write_text(api.write_lock(legacy["packages"]))
            state = store / ".agent-install/environment.json"
            state.write_text(json.dumps(dict(version=1, packages=[], roots=[])))
            plan = api.build_install_plan(catalog, ["new"], target=str(Path(tmp) / "ide"))
            old_source = catalog / "modules/old/src/mod.py"
            old_source.write_text("VALUE = 2")
            projection = install_records.project(store, plan)
            install_records.write(store, projection, ["codex"], activate=True)
            saved = json.loads(state.read_bytes())
            self.assertEqual(saved["roots"], ["new", "old"])
            self.assertEqual(len(saved["packages"]), 3)
            for item in saved["packages"]:
                self.assertEqual(item["target"], "modules/" + item["name"])
                self.assertEqual(item["store_path"], item["target"])
            self.assertEqual(install_records.project(store, plan)[1], saved)
            (store / "modules/old/src/mod.py").write_text("local edit")
            with self.assertRaisesRegex(api.InstallPlanError, "retained package changed"):
                install_records.project(store, plan)
            self.assertEqual(json.loads(state.read_bytes()), saved)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertNotIn("def build_install_plan", text)
        self.assertNotIn("def apply_plan", text)

    def test_install_preview_and_apply_refuse_upgrade(self):
        with tempfile.TemporaryDirectory(prefix="agent-install-") as tmp:
            catalog = Path(tmp) / "catalog"
            store = Path(tmp) / "store"
            catalog.mkdir()
            store.mkdir()
            for name, deps in (("b", None), ("a", {"b": ">=2026.12.19.1,<2027.01.01.1"})):
                root = catalog / name
                (root / "src").mkdir(parents=True)
                (root / "manifest.yaml").write_text(_manifest(name, deps=deps), encoding="utf-8")
                (root / "src" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            self.assertEqual(payload["operation"], "install")
            self.assertFalse((store / "modules").exists())
            apply = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--source", str(catalog),
                 "--store", str(store), "--packages", "a", "--approve", payload["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(apply.returncode, 0, apply.stderr)
            self.assertTrue((store / "modules" / "a" / "src" / "mod.py").is_file())
            (catalog / "a" / "manifest.yaml").write_text(
                _manifest("a", "2026.12.19.2", {"b": ">=2026.12.19.1,<2027.01.01.1"}), encoding="utf-8")
            refused = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source", str(catalog),
                 "--store", str(store), "--packages", "a"],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(refused.returncode, 0)
            version = yaml.safe_load((store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
            self.assertEqual(version, "2026.12.19.1")

    def test_python_api_packages_stays_names_only(self):
        """install.py --packages keeps name semantics: path tokens fail before any store write."""
        with tempfile.TemporaryDirectory(prefix="agent-install-api-") as tmp:
            store = Path(tmp) / "store"
            store.mkdir()
            before = sorted(p.relative_to(store) for p in store.rglob("*"))
            for token in (
                str(AGENT / "skills" / "agent-publish"),
                str(AGENT / "skills" / "kb-publish"),
                "./agent/skills/agent-publish",
            ):
                for action in ("preview", "apply"):
                    completed = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), action, "--source", str(AGENT),
                         "--store", str(store), "--packages", token],
                        check=False, capture_output=True, text=True,
                    )
                    self.assertNotEqual(completed.returncode, 0, token + completed.stdout + completed.stderr)
                    self.assertEqual(sorted(p.relative_to(store) for p in store.rglob("*")), before)
            # Package names keep working and resolve the full publish closure.
            preview = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--source", str(AGENT),
                 "--store", str(store), "--packages", "agent-publish"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            payload = json.loads(preview.stdout)
            names = [item["name"] for item in payload["packages"]]
            self.assertIn("agent-publish", names)
            self.assertIn("platform/distribution/publishing", names)
            self.assertEqual(sorted(p.relative_to(store) for p in store.rglob("*")), before)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        positives = [item for item in samples["samples"] if item["expect"] == "agent-install"]
        negatives = [item for item in samples["samples"] if item["expect"] != "agent-install"]
        self.assertTrue(positives)
        self.assertTrue(negatives)
        self.assertTrue(any(item["expect"] == "agent-upgrade" for item in negatives))
        self.assertTrue(any(item["expect"] == "agent-repair" for item in negatives))


if __name__ == "__main__":
    unittest.main()
