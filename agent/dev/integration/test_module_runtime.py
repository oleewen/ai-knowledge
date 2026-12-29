"""从仓库外验证清单安装和模块公开命令。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support import bash5, isolated_install

ROOT = Path(__file__).resolve().parents[3]
BASH = bash5()


class ModuleRuntime(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.home),
                        AGENT_INSTALL_PYTHON=sys.executable, KNOWLEDGE_PYTHON=sys.executable,
                        PYTHONDONTWRITEBYTECODE="1")

    def invoke(self, *args, code=0):
        result = subprocess.run(args, cwd=self.home, env=self.env, text=True,
                                capture_output=True, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def install_runtime_fixture(self, scope, packages):
        project = self.home / "project"
        project.mkdir(exist_ok=True)
        target = project if scope == "project" else self.home
        result = isolated_install(ROOT, target, packages)
        self.assertEqual(result.returncode, 0, result.stderr)
        store = target / ".agents"
        self.env["HOME"] = str(target)
        skill = packages.split(",")[0]
        self.assertTrue((target / ".codex/skills" / skill).samefile(store / "skills" / skill))
        with self.subTest(resource="configs"):
            self.assertTrue((store / "configs").is_file())
        return store

    def test_install_contracts(self):
        store = self.install_runtime_fixture("home", "agent-install")
        for path in ("engineering/contracts/CONVENTIONS.md", "engineering/contracts/git.md",
                     "writing/contracts/documents/markdown.md", "foundation/scripts/lib/docs-core.sh",
                     "foundation/scripts/lib/resolve.sh"):
            self.assertTrue((store / "modules/core" / path).is_file(), path)
        cli = store / "skills/agent-install/scripts"
        self.assertIn("--packages", self.invoke(BASH, cli / "agent-install.sh", "preview", "--help"))
        preview = self.invoke(sys.executable, "-B", cli / "install.py", "preview",
                              "--home", self.home / "candidate",
                              "--packages", "agent-install")
        plan = json.loads(preview)
        self.assertIn("approval", plan)
        self.assertFalse(plan["regression"]["ready"])
        self.assertIn("agent-install", {p["name"] for p in plan["lock"]["packages"]})
        candidate = self.home / "candidate"
        self.assertFalse(candidate.exists())
        error = self.invoke(sys.executable, "-IB", cli / "install.py", "apply",
                            "--home", candidate, "--packages", "agent-install",
                            "--approve", plan["approval"], code=1)
        self.assertIn("源码", error)
        self.assertFalse(candidate.exists())

    def test_federation_project_layout(self):
        store = self.install_runtime_fixture("project", "kb-link")
        core = store / "modules/core/foundation/scripts/lib/docs-core.sh"
        self.assertTrue(core.is_file())
        output = self.invoke(BASH, "-ec", 'source "$1"; probe_agent_install_root root dir; '
                             'test "$dir" = .agents; resolve_docs_core_path', "_", core)
        self.assertEqual(Path(output.strip()).resolve(), core)

    def test_module_commands(self):
        store = self.install_runtime_fixture("home", "kn-ontology,sdx-architecture,kb-upgrade,knowledge/ontology/engine")
        modules = store / "modules"
        probe = self.home / "probe"
        probe.write_text("abc")
        # TMPDIR 可在元库内。只读探测独立缺失目录，避免继承上层 .docsconfig。
        missing = Path(self.home.anchor) / f"missing-{self.home.name}"
        self.assertFalse(missing.exists())
        cases = (
            ("knowledge/instance/cli/scripts/validate-knowledge.sh", ["--json", "--write"], "只读", 1),
            ("knowledge/instance/cli/scripts/validate_knowledge.py", ["--json", "--scenario", "invalid"], "invalid", 1),
            ("knowledge/instance/cli/scripts/knowledge-evidence.py", ["check", "--doc", "."], "SKIP", 0),
            ("knowledge/federation/docs-link.sh", ["--help"], "--check", 0),
            ("knowledge/federation/federation-write.py", ["fingerprint", "probe"], "sha256", 0),
            ("sdx/architecture/labels.py", ["--docs-dir", missing], "", 0),
            ("knowledge/distribution/upgrade-compat.py", ["--doc", "missing"], "can_advance_version", 1),
            ("knowledge/ontology/cli/scripts/validate-ontology.sh", ["generate", "--help"], "--perspective", 0),
        )
        before = {p: p.stat().st_mtime_ns for p in self.home.rglob("*")}
        for path, args, expected, code in cases:
            with self.subTest(path=path):
                runner = [BASH] if path.endswith(".sh") else [sys.executable, "-B"]
                output = self.invoke(*runner, modules / path, *args, code=code)
                if expected:
                    self.assertIn(expected, output)
                else:
                    self.assertEqual("", output)
                self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.home.rglob("*")})
        output = self.invoke(BASH, modules / "knowledge/ontology/cli/scripts/validate-ontology.sh",
                             "generate")
        self.assertIn("[OK] build_id", output)
        generated = modules / "knowledge/ontology/model/generated"
        for filename in ("vocabulary.ttl", "shapes.ttl", "profile.schema.json", "capabilities.json"):
            self.assertGreater((generated / filename).stat().st_size, 0)

    def test_sdx_ignores_legacy_lib(self):
        script = self.home / "validate-prd.sh"
        script.write_bytes((ROOT / "agent/modules/sdx/prd/src/sdx-prd/validate-prd.sh").read_bytes())
        legacy = self.home / "scripts/lib"
        legacy.mkdir(parents=True)
        (legacy / "docsconfig.sh").touch()
        (legacy / "bash.sh").write_text("exit 42")
        self.assertIn("未找到 Agent 根", self.invoke(BASH, script, code=1))


if __name__ == "__main__":
    unittest.main()
