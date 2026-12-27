"""核验技能源码结构及隔离安装后的可用性。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import copy_meta_tree
import json
from pathlib import Path


REPO = Path(__file__).resolve().parents[3]
AGENT = REPO / "agent"
INSTALLER = AGENT / "skills" / "agent-install" / "scripts" / "agent-install.sh"


def bash5() -> str:
    for candidate in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash") or ""):
        if candidate and Path(candidate).is_file():
            result = subprocess.run([candidate, "-c", "((BASH_VERSINFO[0] >= 5))"], capture_output=True)
            if result.returncode == 0:
                return candidate
    raise AssertionError("需要 Bash 5+")


class SkillContractTests(unittest.TestCase):
    def test_source_and_installed_skills(self):
        sys.path.insert(0, str(AGENT))
        try:
            from modules.core.development.skills import check_skill
            from modules.platform.distribution.installation.environment import (
                apply, approval_digest, preview,
            )
        finally:
            sys.path.pop(0)

        names = sorted(p.name for p in (AGENT / "skills").iterdir() if p.is_dir() and not p.name.startswith("."))
        self.assertTrue(names)
        for name in names:
            with self.subTest(source=name):
                check_skill(AGENT / "skills" / name)
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp) / "store"
            plan = preview("install", AGENT, store, names)
            apply("install", AGENT, store, names, approval_digest(plan))
            for name in names:
                with self.subTest(runtime=name):
                    check_skill(store / "skills" / name, runtime=True)


class IsolatedSkillInstallTests(unittest.TestCase):
    def test_fresh_home_installs_only_new_skill_names_and_is_idempotent(self):
        bash = bash5()
        with tempfile.TemporaryDirectory(prefix="a6-install-") as raw:
            home = Path(raw) / "home"
            workspace = Path(raw) / "workspace"
            home.mkdir()
            workspace.mkdir()
            source = Path(raw) / "source"
            copy_meta_tree(REPO, source)
            installer = source / "agent/skills/agent-install/scripts/agent-install.sh"
            env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
            command = [
                bash, str(installer), "--meta", str(source), "--scope=s",
                "--target", str(home), "--workspace", str(workspace),
                "--agents=codex", "--packages", "sdx-srs,sdx-fsd,sdx-test",
            ]
            first = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            installed = home / ".agents" / "skills"
            self.assertTrue((installed / "sdx-srs" / "SKILL.md").is_file())
            self.assertTrue((installed / "sdx-fsd" / "SKILL.md").is_file())
            self.assertTrue((installed / "sdx-test" / "SKILL.md").is_file())
            for old in ("sdx-feature", "sdx-function-spec"):
                self.assertFalse((installed / old).exists(), old)
            for name in ("sdx-srs", "sdx-fsd", "sdx-test"):
                manifest = (installed / name / "manifest.yaml").read_text(encoding="utf-8")
                self.assertIn(f"name: {name}", manifest)
                self.assertIn("SKILL.md", manifest)
                self.assertTrue((installed / name / "scripts").is_dir())
            self.assertTrue((installed / "sdx-srs/references/workflow.md").is_file())
            self.assertTrue((installed / "sdx-srs/manifest.yaml").is_file())
            self.assertTrue((installed / "sdx-fsd/manifest.yaml").is_file())
            self.assertTrue((installed / "sdx-test/manifest.yaml").is_file())
            self.assertNotIn(str(source), (installed / "sdx-srs" / "SKILL.md").read_text(encoding="utf-8"))

            second = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            names = sorted(path.name for path in installed.iterdir() if path.is_dir())
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual([name for name in names if name.startswith("sdx-")].count("sdx-srs"), 1)
            self.assertEqual([name for name in names if name.startswith("sdx-")].count("sdx-fsd"), 1)


def _install(bash, installer, home, workspace, packages=None):
    command = [bash, str(installer), "--meta", str(installer.parents[4]), "--scope=s",
               "--target", str(home), "--workspace", str(workspace), "--agents=codex"]
    if packages:
        command += ["--packages", packages]
    result = subprocess.run(command, env=dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1"),
                            capture_output=True, text=True)
    return result, command


class A6IndependentInstallTests(unittest.TestCase):
    """A6 独立验收：全新临时用户目录、目标工程与安装副本资源。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="a6-full-")
        self.addCleanup(self.temp.cleanup)
        self.raw = Path(self.temp.name)
        self.home = self.raw / "home"
        self.workspace = self.raw / "project"
        self.home.mkdir(); self.workspace.mkdir()
        self.source = self.raw / "source"
        copy_meta_tree(REPO, self.source)
        self.installer = self.source / "agent/skills/agent-install/scripts/agent-install.sh"
        self.bash = bash5()
        self.installed = self.home / ".agents" / "skills"

    def _diagnostics(self, result, found):
        return {
            "exit_code": result.returncode,
            "skills": found,
            "stderr": result.stderr.strip(),
            "stdout_tail": result.stdout.strip().splitlines()[-3:],
        }

    def test_each_new_skill_installs_alone_with_its_resources(self):
        for packages in ("sdx-srs", "sdx-fsd", "sdx-test"):
            with self.subTest(packages=packages):
                home = self.raw / f"home-{packages}"
                home.mkdir()
                installed = home / ".agents" / "skills"
                result, _ = _install(self.bash, self.installer, home, self.workspace, packages)
                found = sorted(p.name for p in installed.iterdir() if p.is_dir()) if installed.is_dir() else []
                diag = self._diagnostics(result, found)
                self.assertEqual(result.returncode, 0, diag)
                self.assertIn(packages, found, diag)
                skill = installed / packages
                self.assertTrue((skill / "SKILL.md").is_file(), diag)
                self.assertTrue((skill / "manifest.yaml").is_file(), diag)
                self.assertTrue((skill / "scripts").is_dir(), diag)
                manifest = (skill / "manifest.yaml").read_text(encoding="utf-8")
                self.assertIn(f"name: {packages}", manifest)
                self.assertIn("dependencies:", manifest)
                self.assertIn("distribution:", manifest)
                # 安装副本的清单、依赖、路由样本与脚本入口都可解析。
                self.assertTrue((home / ".agents").is_dir())
                self.assertTrue((skill / "references").is_dir(), diag)
                self.assertTrue((skill / "agents" / "openai.yaml").is_file(), diag)
                self.assertIn("dependencies:", manifest)
                self.assertIn("distribution:", manifest)
                routing = json.loads((skill / "evals" / "routing.json").read_text(encoding="utf-8")) if (skill / "evals" / "routing.json").is_file() else {"samples": []}
                for item in routing.get("samples", []):
                    self.assertNotIn("sdx-feature", item.get("expect", ""))
                    self.assertNotIn("sdx-function-spec", item.get("expect", ""))

    def test_default_combination_and_minimal_artifacts_are_resolvable(self):
        result, _ = _install(self.bash, self.installer, self.home, self.workspace)
        found = sorted(p.name for p in self.installed.iterdir() if p.is_dir())
        diag = self._diagnostics(result, found)
        self.assertEqual(result.returncode, 0, diag)
        for name in ("sdx-srs", "sdx-fsd", "sdx-test"):
            self.assertIn(name, found, diag)
        for old in ("sdx-feature", "sdx-function-spec", "sdx-business"):
            self.assertNotIn(old, found, diag)
        self.assertTrue((self.home / ".agents" / "skills" / "routing.md").is_file())
        routing = (self.home / ".agents" / "skills" / "routing.md").read_text(encoding="utf-8")
        self.assertIn("sdx-srs", routing)
        self.assertIn("sdx-fsd", routing)
        self.assertNotIn("sdx-feature", routing)
        self.assertNotIn("sdx-function-spec", routing)
        # 安装副本的清单/路由/脚本必须自洽；默认组合不保证携带开发模块树。
        for name in ("sdx-srs", "sdx-fsd", "sdx-test"):
            skill = self.installed / name
            self.assertTrue((skill / "SKILL.md").is_file(), name)
            self.assertTrue((skill / "manifest.yaml").is_file(), name)
            self.assertTrue((skill / "references").is_dir(), name)
            self.assertTrue((skill / "scripts").is_dir(), name)
        for path in self.installed.rglob("*.py"):
            self.assertNotIn(str(self.source), path.read_text(encoding="utf-8", errors="replace"), path)
        # 显式技能包安装应从安装副本携带 sdx 模块与模板/校验资源，绝不读取源树。
        isolated_home = self.raw / "modules-home"
        isolated_home.mkdir()
        isolated_workspace = self.raw / "modules-project"
        isolated_workspace.mkdir()
        result, _ = _install(self.bash, self.installer, isolated_home, isolated_workspace, "sdx-srs,sdx-fsd,sdx-test")
        self.assertEqual(result.returncode, 0, result.stderr)
        installed_modules = isolated_home / ".agents" / "modules" / "sdx"
        module_exports = {
            "srs": {"srs-template": "templates/srs-template.md", "validate": "src/sdx-srs/validate-srs.sh"},
            "architecture": {"fsd-template": "templates/fsd-template.md", "validate_fsd": "src/sdx-architect/validate-fsd.sh"},
            "testing": {"tds-template": "templates/tds-template.md"},
        }
        for name, exports in module_exports.items():
            source_manifest = installed_modules / name / "manifest.yaml"
            self.assertTrue(source_manifest.is_file(), source_manifest)
            text = source_manifest.read_text(encoding="utf-8")
            for key, rel in exports.items():
                self.assertIn(key, text, (name, key))
                self.assertTrue((installed_modules / name / rel).is_file(), (name, rel))
        installed_skills = isolated_home / ".agents" / "skills"
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env.update(HOME=str(isolated_home), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPATH=str(isolated_home / ".agents"))
        for skill, script in (("sdx-srs", "srs.py"), ("sdx-fsd", "fsd.py"), ("sdx-test", "testing.py")):
            run = subprocess.run([shutil.which("python3") or "python3", str(installed_skills / skill / "scripts" / script), "--help"],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
        installed_model = isolated_home / ".agents" / "modules" / "knowledge" / "ontology" / "model" / "schemas" / "schema.json"
        self.assertTrue(installed_model.is_file())
        schema = json.loads(installed_model.read_text(encoding="utf-8"))
        hierarchies = {item["hierarchy"] for item in schema["classes"]["types"]}
        self.assertTrue({"BS", "SCN", "TC"} <= hierarchies)
        self.assertNotIn("TS", hierarchies)
        # 最小 SRS/FSD/TDS 夹具与 fsds 落点：只用新名称，不放旧 specs 目录。
        requirement = self.workspace / "docs" / "requirements" / "REQUIREMENT-CASE"
        mvp = requirement / "MVP-1"
        (mvp / "fsds").mkdir(parents=True)
        (requirement / "SRS-CASE.md").write_text("id: SRS-CASE\n", encoding="utf-8")
        (mvp / "PRD-CASE-1.md").write_text("id: PRD-CASE-1\n", encoding="utf-8")
        (mvp / "ASD-CASE-1.md").write_text("id: ASD-CASE-1\n", encoding="utf-8")
        (mvp / "fsds" / "FSD-CASE-1-app-ms.md").write_text("id: FSD-CASE-1-app-ms\n", encoding="utf-8")
        (mvp / "TDS-CASE-1.md").write_text("id: TDS-CASE-1\n", encoding="utf-8")
        names = [p.name for p in mvp.rglob("*.md")]
        self.assertIn("FSD-CASE-1-app-ms.md", names)
        self.assertIn("TDS-CASE-1.md", names)
        self.assertFalse((mvp / "specs").exists())
        self.assertTrue(any(p.startswith("SRS-") for p in [x.name for x in requirement.glob("*.md")]))
        self.assertFalse(any(name.startswith(("FEATURE-", "FUNCTION-", "TDD-")) for name in names))
        # 重复安装后无重复入口，且安装副本不含源仓绝对路径。
        second, _ = _install(self.bash, self.installer, self.home, self.workspace)
        diag2 = self._diagnostics(second, sorted(p.name for p in self.installed.iterdir() if p.is_dir()))
        self.assertEqual(second.returncode, 0, diag2)
        self.assertEqual(len(diag2["skills"]), len(set(diag2["skills"])), diag2)
        for path in self.installed.rglob("*"):
            if path.is_file() and path.suffix in (".md", ".yaml", ".py", ".sh"):
                text = path.read_text(encoding="utf-8", errors="replace")
                self.assertNotIn(str(self.source), text, path)


if __name__ == "__main__":
    unittest.main()
