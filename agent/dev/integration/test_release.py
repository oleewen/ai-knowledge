"""发布脚本：预览、摘要失败与回滚。"""
from __future__ import annotations

import json
import os
import sys
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from modules.core.foundation.common.filesystem import transaction as tx
from modules.platform.distribution import resolution
from modules.platform.distribution.installation import source_install
from task6_support import sample_skill
from release_support import CONTEXT, candidates, resolve, BOOTSTRAP, SOURCE_SH, VERSION_SH, _bash5, _manifest, _snapshot


class ReleaseShellTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="release-shell-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bash = _bash5()

    def write(self, relative: str, body: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def run_bash(self, script: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        merged = os.environ.copy()
        if env:
            merged.update(env)
        return subprocess.run(
            [self.bash, "-c", script],
            cwd=self.root,
            capture_output=True,
            text=True,
            env=merged,
        )

    def test_shell_package_serial_compares_as_integer(self):
        script = textwrap.dedent(
            f"""
            set -euo pipefail
            source "{VERSION_SH}"
            source "{SOURCE_SH}"
            package_version_compare 2026.12.16.10 2026.12.16.2
            [[ $? -eq 0 ]]
            set +e
            package_version_compare 2026.12.16.2 2026.12.16.10
            lower=$?
            package_version_compare 2026.12.16.02 2026.12.16.2
            same=$?
            set -e
            [[ "$lower" -eq 2 ]]
            [[ "$same" -eq 1 ]]
            version_compare 2026.1020.10 2026.1020.9
            [[ "$(version_normalize 2026.1020.10)" == 2026.1020.10 ]]
            [[ "$(source_accept_recorded_version 2026.1020.10)" == 2026.1020.10 ]]
            if source_accept_recorded_version 2026.12.16.10; then exit 1; fi
            ! source_accept_recorded_version 2026.1020.08
            ! source_accept_recorded_version 26.10.20
            ! version_normalize 2026.0229.1
            version_normalize 2028.0229.1
            """
        )
        from modules.core.development.packaging import release
        self.assertEqual(max(("2026.1216.2", "2026.1216.10", "2026.1216.9"), key=release), "2026.1216.10")
        result = self.run_bash(script)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_preview_profiles_keep_empty_homes(self):
        self.check_profiles(existing=False)

    def test_preview_runs_after_existing_agent_load(self):
        self.check_profiles(existing=True)

    def check_profiles(self, existing):
        span = "[1.0.0, 2.0.0)"
        specs = {
            "core/foundation": ("module", None),
            "core/engineering": ("module", {"core/foundation": span}),
            "knowledge/ontology/model": ("module", {"core/foundation": span}),
            "knowledge/instance": ("module", {"knowledge/ontology/model": span}),
            "knowledge/ontology/engine": ("module", {"knowledge/ontology/model": span}),
            "sdx": ("module", {"core/foundation": span}),
            "core/development": ("module", {"core/foundation": span}),
            "full": (
                "module",
                {
                    "core/engineering": span,
                    "knowledge/instance": span,
                    "knowledge/ontology/engine": span,
                    "sdx": span,
                    "core/development": span,
                },
            ),
        }
        for name, (kind, deps) in specs.items():
            self.write(f"agent/modules/{name}/run", "hello")
            self.write(f"agent/modules/{name}/manifest.yaml", json.dumps(dict(
                schema=2, kind=kind, name=name, version="2026.1228.1", contract="1.0.0",
                exports={"api": "run"}, dependencies=deps or {}, distribution={"include": ["run"]})))
        if existing:
            sample_skill(self.root)
        homes = self.root / "homes"
        homes.mkdir()
        expected = {
            "minimal": "core/foundation",
            "engineering": "core/foundation,core/engineering",
            "knowledge": "core/foundation,knowledge/ontology/model,knowledge/instance",
            "ontology": "core/foundation,knowledge/ontology/model,knowledge/ontology/engine",
            "sdx": "core/foundation,sdx",
            "development": "core/foundation,core/development",
            "full": ",".join(
                [
                    "core/foundation",
                    "core/development",
                    "core/engineering",
                    "knowledge/ontology/model",
                    "knowledge/instance",
                    "knowledge/ontology/engine",
                    "sdx",
                    "full",
                ]
            ),
        }
        for profile, closure in expected.items():
            home = homes / profile
            home.mkdir()
            names = closure.split(",")
            if existing:
                install = source_install.Install(home, meta=self.root, packages=("sample",))
                install.apply(install.preview()["approval"], gate=lambda _: "isolated-round")
                self.assertTrue((home / ".agents/skills/sample/SKILL.md").is_file())
            before = _snapshot(home)
            result = subprocess.run(
                [self.bash, str(BOOTSTRAP), "--components=agent", "--preview", "--agents=codex",
                 "--meta", str(self.root), "--packages", names[-1]],
                env=dict(os.environ, HOME=str(home), AGENT_INSTALL_PYTHON=sys.executable),
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("预览 agent-install", result.stdout)
            plan = json.loads(result.stdout.splitlines()[1])
            packages = [row["name"] for row in plan["lock"]["packages"]]
            self.assertCountEqual(packages, names + (["sample"] if existing else []), profile)
            self.assertEqual(_snapshot(home), before)

    def test_digest_error_does_not_switch_target(self):
        manifest = self.write("alpha/manifest.yaml", _manifest("alpha", "2026.1216.1"))
        target = self.root / "target"
        target.mkdir()
        (target / "manifest.lock").write_bytes(b"old-lock\n")
        (target / "alpha.txt").write_bytes(b"old-alpha\n")
        before = _snapshot(target)
        lock = resolve(self.root, "alpha").lock
        lock["packages"][0]["artifact_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "missing or changed release.*alpha"):
            resolution.replay(resolution.dump_lock(lock), candidates(self.root), **CONTEXT)
        self.assertEqual(_snapshot(target), before)
        self.assertEqual(manifest.is_file(), True)

    def test_verify_failure_restores_lock_and_written_packages(self):
        target = self.root / "target"
        target.mkdir()
        (target / "manifest.lock").write_bytes(b"old-lock\n")
        (target / "pkg" / "a.txt").parent.mkdir(parents=True)
        (target / "pkg" / "a.txt").write_bytes(b"old-a\n")
        changes = {"pkg/a.txt": tx.File(b"new-a"), "pkg/b.txt": tx.File(b"new-b"),
                   "manifest.lock": tx.File(b"new-lock")}

        def reject():
            self.assertEqual((target / "manifest.lock").read_bytes(), b"new-lock")
            self.assertEqual((target / "pkg/b.txt").read_bytes(), b"new-b")
            raise ValueError("安装校验失败")

        with self.assertRaisesRegex(ValueError, "安装校验失败"):
            tx.commit(target, changes, tx.snapshot(target, changes), verify=reject)
        self.assertEqual((target / "manifest.lock").read_bytes(), b"old-lock\n")
        self.assertEqual((target / "pkg" / "a.txt").read_bytes(), b"old-a\n")
        self.assertFalse((target / "pkg" / "b.txt").exists())


if __name__ == "__main__":
    unittest.main()
