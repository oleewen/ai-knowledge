"""agent-install package contract and thin install orchestration."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "install.py"


class AgentInstallPackageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name).resolve()
        self.home = self.repo / "home"
        self.home.mkdir()
        self.agent = self.repo / "agent"
        self.operator = self.repo / "operator"
        self.operator.mkdir()

    def package(self, name, *dependencies, kind="module", serial=1):
        root = self.agent / (kind + "s") / name
        root.mkdir(parents=True, exist_ok=True)
        entry = "SKILL.md" if kind == "skill" else "mod.py"
        (root / entry).write_text(f"---\nname: {name}\n---\n" if kind == "skill" else "VALUE = 1\n")
        manifest = dict(schema=2, kind=kind, name=name, version=f"2026.1228.{serial}",
                        contract="1.0.0", dependencies={d: "[1.0.0, 2.0.0)" for d in dependencies},
                        exports={"entry": entry}, distribution={"include": [entry]})
        (root / "manifest.yaml").write_text(json.dumps(manifest))
        return root

    def invoke(self, action, names, *extra):
        return subprocess.run(
            [sys.executable, "-IB", SCRIPT, action, "--meta", self.repo,
             "--home", self.home, "--packages", names, *extra],
            env=dict(os.environ, HOME=str(self.operator)), capture_output=True, text=True,
        )

    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        self.addCleanup(sys.path.pop, 0)
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-install"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("agent-upgrade", text)
        self.assertIn("agent-install", text)
        self.assertNotIn("skill-upgrade", text)

    def test_partial_legacy_state_is_not_silently_rebuilt(self):
        self.package("new")
        state = self.home / ".agents/.agent-install/environment.json"
        state.parent.mkdir(parents=True)
        original = b'{"version":1,"packages":[],"roots":["old"]}'
        state.write_bytes(original)
        for action in ("preview", "apply"):
            result = self.invoke(action, "new")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("记录缺失", result.stderr)
            self.assertEqual(state.read_bytes(), original)
            self.assertFalse((self.home / ".agents/manifest.lock").exists())

    def test_old_manifest_rejected_even_with_matching_package_name(self):
        path = self.package("old") / "manifest.yaml"
        path.write_text('schema_version: 1\nkind: module\nname: old\nversion: "2026.12.19.1"\n')
        for action in ("preview", "apply"):
            self.assertNotEqual(self.invoke(action, "old").returncode, 0)
            self.assertFalse(list(self.home.iterdir()))

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertNotIn("def build_install_plan", text)
        self.assertNotIn("def apply_plan", text)

    def test_changed_version_invalidates_approval_before_regression(self):
        self.package("b")
        self.package("a", "b")
        preview = self.invoke("preview", "a")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        payload = json.loads(preview.stdout)
        self.assertEqual({p["name"] for p in payload["lock"]["packages"]}, {"a", "b"})
        self.package("a", "b", serial=2)
        result = self.invoke("apply", "a", "--approve", payload["approval"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("重新预览", result.stderr)
        self.assertFalse(list(self.home.iterdir()))
        self.assertFalse((self.repo / ".agent-regression").exists())

    def test_python_api_packages_stays_names_only(self):
        dep = "platform/distribution/publishing"
        self.package(dep)
        for name in ("agent-publish", "kb-publish"):
            root = self.package(name, dep, kind="skill")
            for token in (str(root), "./agent/skills/" + name):
                for action in ("preview", "apply"):
                    result = self.invoke(action, token)
                    self.assertNotEqual(result.returncode, 0, token)
                    self.assertFalse(list(self.home.iterdir()))
            result = self.invoke("preview", name)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual({row["name"] for row in plan["lock"]["packages"]}, {name, dep})
            self.assertFalse(list(self.home.iterdir()))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        positives = [item for item in samples["samples"] if item["expect"] == "agent-install"]
        negatives = [item for item in samples["samples"] if item["expect"] != "agent-install"]
        self.assertTrue(positives)
        self.assertTrue(negatives)
        self.assertTrue(any(item["expect"] == "agent-upgrade" for item in negatives))
        self.assertTrue(any(item["expect"] == "agent-remove" for item in negatives))


if __name__ == "__main__":
    unittest.main()
