"""发布专项：版本排序与 release_plan。

同日流水号按整数比较，区间右端排除，冲突链不返回部分计划。
有效锁复用精确版本。摘要与字节不一致时拒绝切换。未变化的包不进入发布列表。
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "agent" / "modules" / "platform" / "distribution" / "src"
BOOTSTRAP = REPO / "bootstrap.sh"
VERSION_SH = REPO / "agent" / "modules" / "core" / "foundation" / "scripts" / "lib" / "version.sh"
SOURCE_SH = REPO / "agent" / "skills" / "docs-upgrade" / "scripts" / "lib" / "source.sh"

SPAN = ">=2026.12.01.1,<2027.01.01.1"
sys.path.insert(0, str(SRC))


def _bash5() -> str:
    for candidate in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", "bash"):
        path = candidate if candidate.startswith("/") else shutil.which(candidate)
        if not path or not os.access(path, os.X_OK):
            continue
        probe = subprocess.run(
            [path, "-c", "(( BASH_VERSINFO[0] >= 5 ))"],
            capture_output=True,
            text=True,
        )
        if probe.returncode == 0:
            return path
    raise AssertionError("未找到 Bash 5+")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(name: str, version: str, dependencies: dict[str, str] | None = None, kind: str = "module") -> str:
    lines = [f"kind: {kind}", f"name: {name}", f'version: "{version}"', "dependencies:"]
    if dependencies:
        for dep, constraint in dependencies.items():
            lines.append(f'  {dep}: "{constraint}"')
    return "\n".join(lines) + "\n"


def _snapshot(root: Path) -> dict[str, object]:
    files: dict[str, object] = {}
    dirs: list[str] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            files[rel] = ("symlink", os.readlink(path))
        elif path.is_dir():
            dirs.append(rel)
        elif path.is_file():
            files[rel] = path.read_bytes()
    return {"dirs": dirs, "files": files}


class ReleasePlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="release-plan-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bash = _bash5()

    def write(self, relative: str, body: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def load_release_plan(self):
        release_py = SRC / "release.py"
        self.assertTrue(release_py.is_file(), "缺少接口 release_plan：release.py 不存在")
        from release import release_plan

        return release_plan

    def test_same_day_serial_ten_sorts_above_two(self):
        low = self.write("foundation-low/manifest.yaml", _manifest("core/foundation", "2026.12.16.2"))
        high = self.write("foundation-high/manifest.yaml", _manifest("core/foundation", "2026.12.16.10"))
        skill = self.write(
            "publish/manifest.yaml",
            _manifest(
                "docs-publish",
                "2026.12.16.1",
                {"core/foundation": ">=2026.12.16.1,<2027.01.01.1"},
                kind="skill",
            ),
        )
        preview = self.root / "preview"
        preview.mkdir()
        (preview / "keep.txt").write_text("stay\n", encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan(
            {"packages": {}},
            {"roots": ["docs-publish"], "manifests": self.root, "preview_root": str(preview)},
        )
        self.assertEqual(plan["combination"], ["core/foundation", "docs-publish"])
        by_name = {item["name"]: item for item in plan["releases"]}
        self.assertEqual(set(by_name), {"core/foundation", "docs-publish"})
        self.assertEqual([item["name"] for item in plan["releases"]], ["core/foundation", "docs-publish"])
        foundation = by_name["core/foundation"]
        self.assertEqual(foundation["version"], "2026.12.16.10")
        self.assertNotEqual(foundation["version"], "2026.12.16.2")
        self.assertEqual(foundation["kind"], "module")
        self.assertEqual(foundation["tag"], "modules/core/foundation/v2026.12.16.10")
        self.assertEqual(foundation["artifact"], "releases/2026.12.16.10/core/foundation")
        self.assertEqual(foundation["digest"], _sha(high.read_bytes()))
        self.assertNotEqual(foundation["digest"], _sha(low.read_bytes()))
        published = by_name["docs-publish"]
        self.assertEqual(published["kind"], "skill")
        self.assertEqual(published["version"], "2026.12.16.1")
        self.assertEqual(published["tag"], "skills/docs-publish/v2026.12.16.1")
        self.assertEqual(published["artifact"], "releases/2026.12.16.1/docs-publish")
        self.assertEqual(published["digest"], _sha(skill.read_bytes()))
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual((preview / "keep.txt").read_text(encoding="utf-8"), "stay\n")

    def test_upper_bound_excludes_same_day_serial_ten(self):
        self.write("foundation-low/manifest.yaml", _manifest("core/foundation", "2026.12.16.2"))
        self.write("foundation-high/manifest.yaml", _manifest("core/foundation", "2026.12.16.10"))
        self.write(
            "engineering/manifest.yaml",
            _manifest(
                "core/engineering",
                "2026.12.16.1",
                {"core/foundation": ">=2026.12.16.1,<2026.12.16.10"},
            ),
        )
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan({"packages": {}}, {"roots": ["core/engineering"], "manifests": self.root})
        self.assertEqual(plan["combination"], ["core/foundation", "core/engineering"])
        versions = {item["name"]: item["version"] for item in plan["releases"]}
        self.assertEqual(versions["core/foundation"], "2026.12.16.2")
        self.assertNotIn("2026.12.16.10", versions.values())
        self.assertEqual(_snapshot(self.root), before)

    def test_conflict_chain_is_not_a_partial_plan(self):
        self.write(
            "a/manifest.yaml",
            _manifest("A", "2026.12.16.1", {"B": SPAN}),
        )
        self.write(
            "b/manifest.yaml",
            _manifest("B", "2026.12.16.1", {"A": SPAN}),
        )
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        from packages import PackageResolveError

        with self.assertRaises(PackageResolveError) as caught:
            release_plan({"packages": {}}, {"roots": ["A"], "manifests": self.root})
        self.assertEqual(caught.exception.chain, "A/B/A")
        self.assertEqual(str(caught.exception), "A/B/A")
        self.assertEqual(_snapshot(self.root), before)

    def test_valid_lock_reuses_exact_version(self):
        low = self.write("foundation-low/manifest.yaml", _manifest("core/foundation", "2026.12.16.2"))
        self.write("foundation-high/manifest.yaml", _manifest("core/foundation", "2026.12.16.10"))
        digest = _sha(low.read_bytes())
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan(
            {
                "packages": {},
                "lock": [
                    {
                        "kind": "module",
                        "name": "core/foundation",
                        "version": "2026.12.16.2",
                        "digest": digest,
                    }
                ],
            },
            {"roots": ["core/foundation"], "manifests": self.root},
        )
        self.assertEqual(plan["combination"], ["core/foundation"])
        self.assertEqual(len(plan["releases"]), 1)
        chosen = plan["releases"][0]
        self.assertEqual(chosen["version"], "2026.12.16.2")
        self.assertEqual(chosen["digest"], digest)
        self.assertEqual(chosen["tag"], "modules/core/foundation/v2026.12.16.2")
        self.assertEqual(_snapshot(self.root), before)

    def test_digest_mismatch_raises_and_leaves_tree(self):
        self.write("alpha/manifest.yaml", _manifest("alpha", "2026.12.16.1"))
        preview = self.root / "preview"
        preview.mkdir()
        (preview / "keep.txt").write_bytes(b"preview-root\n")
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        with self.assertRaises(ValueError) as caught:
            release_plan(
                {"packages": {}},
                {
                    "roots": ["alpha"],
                    "manifests": self.root,
                    "preview_root": str(preview),
                    "bytes": {"alpha": b"not-the-manifest"},
                },
            )
        self.assertTrue(str(caught.exception).startswith("摘要异常:"))
        self.assertIn("alpha", str(caught.exception))
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual((preview / "keep.txt").read_bytes(), b"preview-root\n")

    def test_unchanged_package_is_omitted_from_releases(self):
        foundation = self.write("foundation/manifest.yaml", _manifest("core/foundation", "2026.12.16.1"))
        engineering = self.write(
            "engineering/manifest.yaml",
            _manifest("core/engineering", "2026.12.16.3", {"core/foundation": SPAN}),
        )
        digest = _sha(foundation.read_bytes())
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan(
            {"packages": {"core/foundation": {"version": "2026.12.16.01", "digest": digest}}},
            {"roots": ["core/engineering"], "manifests": self.root},
        )
        self.assertEqual(plan["combination"], ["core/foundation", "core/engineering"])
        names = [item["name"] for item in plan["releases"]]
        self.assertEqual(names, ["core/engineering"])
        self.assertEqual(plan["releases"][0]["version"], "2026.12.16.3")
        self.assertEqual(plan["releases"][0]["digest"], _sha(engineering.read_bytes()))
        self.assertEqual(plan["releases"][0]["tag"], "modules/core/engineering/v2026.12.16.3")
        self.assertEqual(_snapshot(self.root), before)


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
            [[ "$(version_normalize 2026.12.16.10)" == 2026.12.16 ]]
            [[ "$(version_normalize 2026.1020.08)" == 2026.10.20 ]]
            [[ "$(version_normalize 26.10.20)" == 2026.10.20 ]]
            [[ "$(source_accept_recorded_version 2026.12.16.10)" == 2026.12.16 ]]
            [[ "$(source_accept_recorded_version 2026.1020.08)" == 2026.10.20 ]]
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
