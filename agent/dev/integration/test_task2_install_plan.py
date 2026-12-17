"""增量任务 2：缺清单预检、不可变预览计划与锁一致性。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "agent/modules/platform/distribution/src"
sys.path.insert(0, str(DIST))
from install_plan import (  # noqa: E402
    InstallPlanError, build_install_plan, load_lock, serialize_plan,
    validate_lock, validate_plan_source, write_lock,
)

INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"


def bash5():
    for p in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash") or ""):
        if p and Path(p).is_file():
            r = subprocess.run([p, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True)
            if r.returncode == 0:
                return p
    raise AssertionError("缺少 Bash 5+")


def manifest(name: str, version: str = "2026.12.16.1", deps: dict[str, str] | None = None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"']
    if deps is not None:
        lines.append("dependencies:")
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines.append("distribution:")
    lines.append("  include: [src/, manifest.yaml]")
    return "\n".join(lines) + "\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def snapshot(root: Path):
    result = []
    if not root.exists():
        return result
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            result.append((rel, b"link:" + os.readlink(p).encode()))
        elif p.is_file():
            result.append((rel, p.read_bytes()))
        elif p.is_dir():
            result.append((rel + "/", b"dir"))
    return result


class Task2InstallPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task2-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.catalog = self.root / "catalog"
        write(self.catalog / "modules/a/manifest.yaml", manifest("a", deps={"b": ">=2026.12.01.1,<2027.01.01.1"}))
        write(self.catalog / "modules/a/src/a.txt", "a\n")
        write(self.catalog / "modules/b/manifest.yaml", manifest("b"))
        write(self.catalog / "modules/b/src/b.txt", "b\n")
        write(self.catalog / "modules/broken/src/x.txt", "orphan\n")

    def test_manifest_and_artifact_digests_are_checked_separately(self):
        plan = build_install_plan(self.catalog, ["b"], target="/target")
        item = plan["packages"][0]
        self.assertEqual(len(item["manifest_digest"]), 64)
        self.assertEqual(len(item["artifact_digest"]), 64)
        self.assertNotEqual(item["manifest_digest"], item["artifact_digest"])
        write(self.catalog / "modules/b/manifest.yaml", manifest("b") + "# changed\n")
        with self.assertRaises(InstallPlanError) as caught:
            validate_plan_source(plan, self.catalog)
        self.assertIn("manifest_digest", str(caught.exception))

    def test_missing_root_or_dependency_manifest_fails_before_any_target_write(self):
        plan = build_install_plan(self.catalog, ["a"], target="/target")
        self.assertEqual(plan["order"], ["b", "a"])
        write(self.catalog / "modules/c/manifest.yaml", manifest("c", deps={"missing": "*"}))
        for request, needle in [("missing", "missing"), ("c", "missing")]:
            with self.assertRaises(InstallPlanError) as caught:
                build_install_plan(self.catalog, [request], target="/target")
            self.assertIn(needle, str(caught.exception))
        with self.assertRaises(InstallPlanError) as caught:
            build_install_plan(self.catalog, ["orphan"], target="/target")
        self.assertIn("orphan", str(caught.exception))

    def test_group_navigation_without_manifest_is_not_an_error(self):
        plan = build_install_plan(self.catalog, ["a"], target="/target")
        self.assertTrue((self.catalog / "modules").is_dir())
        self.assertNotIn("modules", [item["name"] for item in plan["packages"]])

    def test_preview_plan_fixes_version_source_target_manifest_and_artifact_digests(self):
        plan = build_install_plan(self.catalog, ["a"], target="/opt/agents")
        self.assertEqual([p["name"] for p in plan["packages"]], ["b", "a"])
        p = plan["packages"][0]
        for key in ("version", "source", "target", "manifest_digest", "artifact_digest"):
            self.assertTrue(p[key], key)
        self.assertIn("/modules/b", p["source"])
        self.assertIn("/modules/b", p["target"])
        self.assertEqual(len(p["manifest_digest"]), 64)
        self.assertEqual(len(p["artifact_digest"]), 64)

    def test_artifact_change_after_preview_is_rejected(self):
        plan = build_install_plan(self.catalog, ["a"], target="/target")
        write(self.catalog / "modules/a/src/a.txt", "changed\n")
        with self.assertRaises(InstallPlanError) as caught:
            validate_plan_source(plan, self.catalog)
        self.assertIn("artifact_digest", str(caught.exception))

    def test_lock_mismatch_is_zero_write_and_explicit_update_resolves_new_plan(self):
        plan = build_install_plan(self.catalog, ["a"], target="/target")
        lock = [{"kind": "module", "name": item["name"], "version": item["version"],
                 "digest": item["artifact_digest"], "manifest_digest": item["manifest_digest"]}
                for item in plan["packages"]]
        validate_lock(plan, lock)
        bad = [dict(item) for item in lock]
        bad[0]["digest"] = "0" * 64
        with self.assertRaises(InstallPlanError) as caught:
            validate_lock(plan, bad)
        self.assertIn("锁摘要失配", str(caught.exception))
        write(self.catalog / "modules/a/src/a.txt", "updated\n")
        plan2 = build_install_plan(self.catalog, ["a"], target="/target")
        self.assertNotEqual(plan["packages"][1]["artifact_digest"], plan2["packages"][1]["artifact_digest"])

    def test_lock_round_trip_preserves_exact_selection(self):
        plan = build_install_plan(self.catalog, ["a"], target="/target")
        lock = [{"kind": item["kind"], "name": item["name"], "version": item["version"],
                 "artifact_digest": item["artifact_digest"], "manifest_digest": item["manifest_digest"]}
                for item in plan["packages"]]
        lock_file = self.root / "manifest.lock"
        write(lock_file, write_lock(lock))
        loaded = load_lock(lock_file)
        validate_lock(plan, loaded)

    def test_actual_install_entry_rejects_missing_manifest_before_target_write(self):
        home = self.root / "home"
        workspace = home / "ws"
        target = home / ".agents"
        write(target / "keep.txt", "keep\n")
        before = snapshot(home)
        env = dict(os.environ, HOME=str(home), AGENT_INSTALL_PACKAGES="missing")
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages", "missing",
             "--target", str(home), "--agents=codex", "--workspace", str(workspace)],
            capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("missing", result.stdout + result.stderr)
        self.assertEqual(snapshot(home), before)


    def test_actual_preview_plan_execute_and_post_preview_change_rejection(self):
        plan = build_install_plan(self.catalog, ["a"], target="/planned")
        plan_file = self.root / "preview-plan.json"
        write(plan_file, serialize_plan(plan))
        home = self.root / "run-home"
        before = snapshot(home)
        env = dict(os.environ, HOME=str(home), AGENT_INSTALL_PACKAGES="")
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages-file", str(plan_file),
             "--target", str(home), "--agents=codex", "--workspace", str(home / "ws"), "--dry-run"],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("artifact_digest", result.stdout + result.stderr)
        self.assertEqual(snapshot(home), before)
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages-file", str(plan_file),
             "--target", str(home), "--agents=codex", "--workspace", str(home / "ws")],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((home / ".agents/modules/a/src/a.txt").is_file())
        self.assertTrue((home / ".agents/manifest.lock").is_file())
        # Starting from a fresh plan, mutate the artifact and ensure the old preview is rejected before writing.
        plan2 = build_install_plan(self.catalog, ["a"], target=str(home))
        plan_file2 = self.root / "preview-plan-2.json"
        write(plan_file2, serialize_plan(plan2))
        write(self.catalog / "modules/a/src/a.txt", "after-preview\n")
        home2 = self.root / "run-home-2"
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages-file", str(plan_file2),
             "--target", str(home2), "--agents=codex", "--workspace", str(home2 / "ws")],
            capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("artifact_digest", result.stdout + result.stderr)
        self.assertEqual(snapshot(home2), [])


if __name__ == "__main__":
    unittest.main()
