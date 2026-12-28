"""发布脚本：预览、摘要失败与回滚。"""
from __future__ import annotations

import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from release_support import BOOTSTRAP, REPO, SOURCE_SH, SPAN, VERSION_SH, _bash5, _manifest, _sha, _snapshot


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
        merged["BOOTSTRAP_SOURCE_ONLY"] = "1"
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
            highest="$(source_highest_package_version 2026.12.16.2 2026.12.16.10 2026.12.16.9)"
            [[ "$highest" == 2026.12.16.10 ]]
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
        result = self.run_bash(script)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_preview_profiles_keep_empty_homes(self):
        span = SPAN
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
            self.write(f"pkgs/{name}/manifest.yaml", _manifest(name, "2026.12.16.1", deps, kind=kind))
        homes = self.root / "homes"
        homes.mkdir()
        sentinel = self.root / "install-target"
        sentinel.mkdir()
        (sentinel / "manifest.lock").write_bytes(b"old-lock\n")
        (sentinel / "pkg.txt").write_bytes(b"old-pkg\n")
        before = _snapshot(sentinel)
        script = textwrap.dedent(
            f"""
            set -euo pipefail
            source "{BOOTSTRAP}"
            bs_preview_profiles "{self.root / "pkgs"}"
            """
        )
        result = self.run_bash(
            script,
            {
                "BOOTSTRAP_PREVIEW_PROFILES": "1",
                "BOOTSTRAP_PREVIEW_HOME_ROOT": str(homes),
                "HOME": str(sentinel),
            },
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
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
            self.assertIn(f"profile={profile}\n", result.stdout)
            self.assertIn(f"closure={closure}\n", result.stdout)
            self.assertIn(f"preview_home_empty={profile}\n", result.stdout)
            home = homes / profile
            self.assertTrue(home.is_dir(), profile)
            self.assertEqual([path for path in home.rglob("*")], [])
        self.assertEqual(_snapshot(sentinel), before)
        self.assertEqual((sentinel / "manifest.lock").read_bytes(), b"old-lock\n")
        self.assertEqual((sentinel / "pkg.txt").read_bytes(), b"old-pkg\n")

    def test_digest_error_does_not_switch_target(self):
        manifest = self.write("alpha/manifest.yaml", _manifest("alpha", "2026.12.16.1"))
        target = self.root / "target"
        target.mkdir()
        (target / "manifest.lock").write_bytes(b"old-lock\n")
        (target / "alpha.txt").write_bytes(b"old-alpha\n")
        before = _snapshot(target)
        previous = self.root / "previous.json"
        requested = self.root / "packages.json"
        previous.write_text('{"packages": {}}\n', encoding="utf-8", newline="\n")
        requested.write_text(
            textwrap.dedent(
                f"""
                {{
                  "roots": ["alpha"],
                  "manifests": "{self.root}",
                  "bytes": {{"alpha": "not-the-manifest"}}
                }}
                """
            ).strip()
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
        script = textwrap.dedent(
            f"""
            set -euo pipefail
            source "{BOOTSTRAP}"
            declare -F bs_apply_release_plan >/dev/null
            if bs_apply_release_plan "{previous}" "{requested}" "{target}"; then
              exit 86
            fi
            """
        )
        result = self.run_bash(script)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("摘要异常:", result.stderr)
        self.assertEqual(_snapshot(target), before)
        self.assertEqual(manifest.is_file(), True)

    def test_verify_failure_restores_lock_and_written_packages(self):
        target = self.root / "target"
        target.mkdir()
        (target / "manifest.lock").write_bytes(b"old-lock\n")
        (target / "pkg" / "a.txt").parent.mkdir(parents=True)
        (target / "pkg" / "a.txt").write_bytes(b"old-a\n")
        payload = self.root / "payload"
        (payload / "files" / "pkg").mkdir(parents=True)
        (payload / "files" / "pkg" / "a.txt").write_bytes(b"new-a\n")
        (payload / "files" / "pkg" / "b.txt").write_bytes(b"new-b\n")
        (payload / "manifest.lock").write_bytes(b"new-lock\n")
        order = "\n".join(
            [
                f"pkg/a.txt\t{_sha(b'new-a\n')}",
                f"pkg/b.txt\t{_sha(b'new-b\n')}",
                "",
            ]
        )
        (payload / "order").write_text(order, encoding="utf-8", newline="\n")
        script = textwrap.dedent(
            f"""
            set -euo pipefail
            source "{BOOTSTRAP}"
            declare -F bs_switch_packages >/dev/null
            if bs_switch_packages "{target}" "{payload}"; then
              exit 87
            fi
            """
        )
        result = self.run_bash(script, {"BOOTSTRAP_INSTALL_INJECT": "verify"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("摘要异常:", result.stderr)
        self.assertEqual((target / "manifest.lock").read_bytes(), b"old-lock\n")
        self.assertEqual((target / "pkg" / "a.txt").read_bytes(), b"old-a\n")
        self.assertFalse((target / "pkg" / "b.txt").exists())

    def test_preview_runs_after_existing_agent_load(self):
        span = SPAN
        catalog = self.root / "catalog"
        for name, deps in {
            "core/foundation": None,
            "core/engineering": {"core/foundation": span},
            "knowledge/ontology/model": {"core/foundation": span},
            "knowledge/instance": {"knowledge/ontology/model": span},
            "knowledge/ontology/engine": {"knowledge/ontology/model": span},
            "sdx": {"core/foundation": span},
            "core/development": {"core/foundation": span},
            "full": {
                "core/engineering": span,
                "knowledge/instance": span,
                "knowledge/ontology/engine": span,
                "sdx": span,
                "core/development": span,
            },
        }.items():
            path = catalog / name / "manifest.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_manifest(name, "2026.12.16.1", deps), encoding="utf-8", newline="\n")
        fake_home = self.root / "home"
        fake_home.mkdir()
        homes = self.root / "preview-homes"
        homes.mkdir()
        env = os.environ.copy()
        env.update(
            {
                "HOME": str(fake_home),
                "GIT_REPO_URL": str(REPO),
                "GIT_REF": "HEAD",
                "BOOTSTRAP_PREVIEW_PROFILES": "1",
                "BOOTSTRAP_PROFILE_CATALOG": str(catalog),
                "BOOTSTRAP_PREVIEW_HOME_ROOT": str(homes),
            }
        )
        result = subprocess.run(
            [
                self.bash,
                str(BOOTSTRAP),
                "--components=agent",
                "--agents=cursor",
                "--agent-scope=home",
                "--meta",
                str(REPO),
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((fake_home / ".agents" / "skills").is_dir())
        self.assertIn("closure=core/foundation\n", result.stdout)
        self.assertIn("profile=full\n", result.stdout)
        for profile in ("minimal", "engineering", "knowledge", "ontology", "sdx", "development", "full"):
            home = homes / profile
            self.assertTrue(home.is_dir(), result.stdout + result.stderr)
            self.assertEqual([path for path in home.rglob("*")], [])


if __name__ == "__main__":
    unittest.main()
