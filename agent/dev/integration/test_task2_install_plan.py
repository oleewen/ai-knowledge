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
from support import bash5 as _shared_bash5, python as _shared_python

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "agent/modules/platform/distribution/src"
sys.path.insert(0, str(DIST))
from install_plan import (  # noqa: E402
    InstallPlanError, build_install_plan, load_lock, serialize_plan,
    validate_lock, validate_plan_source, write_lock,
)

INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"


def bash5():
    return _shared_bash5()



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

    def install(self, scope, *args, success=True, meta=None, env_packages=''):
        home = self.root / "isolated"
        before = snapshot(home)
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--scope", scope, "--agents=codex", "--workspace", str(home / "ws"),
             *(["--meta", str(meta)] if meta else []), *map(str, args)],
            cwd=self.root, env=dict(os.environ, HOME=str(home), AGENT_INSTALL_PACKAGES=env_packages,
                                    AGENT_INSTALL_PYTHON=sys.executable, PYTHONPATH=""),
            capture_output=True, text=True,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, success, output)
        if not success or "--dry-run" in args:
            self.assertEqual(snapshot(home), before)
            if not success:
                return
        return json.JSONDecoder().raw_decode(output.split("安装计划：", 1)[1])[0]

    def test_scoped_module_only(self):
        name = "core/engineering/common"
        plan = self.install("m", "--packages", name)
        self.assertEqual(plan["order"], [name])
        store = self.root / "isolated/.agents"
        self.assertEqual(list(store.rglob("manifest.yaml")), [store / "modules" / name / "manifest.yaml"])
        self.assertFalse((store / "skills").exists())

    def test_scoped_wrong_root_kind(self):
        self.install("s", "--packages", "a", meta=self.catalog, success=False)
        self.install("m", "--packages", "sdd", success=False)
        fixed = self.root / "fixed.json"
        write(fixed, serialize_plan(build_install_plan(self.catalog, ["a"])))
        self.install("s", "--packages-file", fixed, meta=self.catalog, success=False)

    def test_scoped_paths_match_named_closure_and_installed_runtime(self):
        names = ["core/foundation/common/markdown", "sdd", "core/collaboration/interaction/questioning",
                 "core/collaboration/interaction/grilling", "grilling"]
        preview = self.install("s", "--packages", "sdd,grilling,sdd", "--dry-run")
        self.assertEqual(preview["order"], names)
        installed = self.install("s", "--from", ROOT / "agent/skills/sdd",
                                 "--from", ROOT / "agent/skills/grilling")
        self.assertEqual(installed["packages"], preview["packages"])
        store = self.root / "isolated/.agents"
        self.assertEqual({p.parent.relative_to(store).as_posix() for p in store.rglob("manifest.yaml")},
                         {p["store_path"] for p in preview["packages"]})
        self.assertTrue((store / "modules" / names[2] / "contract.md").is_file())
        subprocess.run([sys.executable, "-B", "-I", "-c",
                        "import sys; sys.path.insert(0, sys.argv[1]); "
                        "from modules.core.foundation.common.markdown import is_paragraph_line; "
                        "assert is_paragraph_line(b'hello')", str(store)], cwd=self.root, check=True)

    def test_scoped_contracts_install_includes_writing_dependency(self):
        module = "core/engineering/contracts"
        plan = self.install("m", "--packages", module)
        self.assertEqual(plan["order"], ["core/foundation/common/markdown", "core/writing", module])
        store = self.root / "isolated/.agents/modules"
        for relative in ("CONVENTIONS.md", "git.md"):
            self.assertEqual((store / module / relative).read_bytes(),
                             (ROOT / "agent/modules" / module / relative).read_bytes())
        self.assertTrue((store / "core/writing/contracts/documents/markdown.md").is_file())

    def test_scoped_preserve_unselected_version(self):
        store = self.root / "isolated/.agents"
        self.install("m", "--packages", "b", meta=self.catalog)
        lock = store / "manifest.lock"
        original = load_lock(lock)[0]
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.12.20.1"))
        write(self.catalog / "modules/d/manifest.yaml", manifest("d"))
        self.install("m", "--packages", "d", meta=self.catalog)
        self.assertIn(original, load_lock(lock))
        self.assertEqual((store / "modules/b/manifest.yaml").read_text(), manifest("b"))
        for file in (".agent-install/ownership.json", "platform-discovery.json"):
            data = json.loads((store / file).read_text())
            self.assertEqual({p["name"]: p["version"] for p in data["packages"]},
                             {"b": "2026.12.16.1", "d": "2026.12.16.1"})
        self.assertEqual(data["lock_sha256"], hashlib.sha256(lock.read_bytes()).hexdigest())

    def test_scoped_frozen_plan_and_lock(self):
        preview = self.install("m", "--packages", "a", "--dry-run", meta=self.catalog)
        plan = self.root / "fixed.json"
        lock = self.root / "fixed.lock"
        write(plan, serialize_plan(preview))
        write(lock, write_lock(preview["packages"]))
        self.assertEqual(self.install("m", "--packages-file", plan, meta=self.catalog), preview)
        self.assertEqual(self.install("m", "--packages", "a", "--lock", lock, meta=self.catalog), preview)
        write(plan, serialize_plan(dict(preview, order=["a", "b"])))
        self.install("m", "--packages-file", plan, meta=self.catalog, success=False)
        write(lock, write_lock(preview["packages"] * 2))
        self.install("m", "--packages", "a", "--lock", lock, meta=self.catalog, success=False)
        write(lock, write_lock(preview["packages"]).replace("2026.12.16", "2026.12.17"))
        self.install("m", "--packages", "a", "--lock", lock, meta=self.catalog, success=False)

    def test_scoped_dependency_errors_are_zero_write(self):
        for dep, version in (("absent", "*"), ("b", ">=2027.01.01.1"), ("a", "*")):
            with self.subTest(dep=dep):
                write(self.catalog / "modules/a/manifest.yaml", manifest("a", deps={dep: version}))
                self.install("m", "--packages", "a", meta=self.catalog, success=False)

    def test_scoped_environment_names(self):
        self.install("s", meta=self.catalog, env_packages="a", success=False)
        plan = self.install("m", meta=self.catalog, env_packages="a")
        self.assertEqual(plan["order"], ["b", "a"])

    def assert_module_rejected(self, name):
        fixed = self.root / "fixed.json"
        write(fixed, serialize_plan(build_install_plan(self.catalog, [name])))
        for flags in (("--dry-run",), ()):
            for selection in (("--packages", name), ("--packages-file", fixed)):
                with self.subTest(selection=selection, flags=flags):
                    self.install("m", *selection, *flags, meta=self.catalog, success=False)

    def test_scoped_upgrade_respects_installed_dependent(self):
        path = self.catalog / "modules/a/manifest.yaml"
        write(path, manifest("a", deps={"b": ">=2026.12.16.1,<2026.12.17.1"}))
        self.install("m", "--packages", "a", meta=self.catalog)
        write(path, manifest("a", deps={"b": "*"}))
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.12.20.1"))
        self.assert_module_rejected("b")

    def test_scoped_parent_cannot_replace_installed_child(self):
        write(self.catalog / "modules/a/manifest.yaml", manifest("a"))
        write(self.catalog / "modules/a/b/manifest.yaml", manifest("a/b"))
        write(self.catalog / "modules/a/b/src/child.txt", "child\n")
        self.install("m", "--packages", "a/b", meta=self.catalog)
        self.assert_module_rejected("a")

    def test_scoped_child_cannot_modify_installed_parent(self):
        write(self.catalog / "modules/a/manifest.yaml", manifest("a"))
        self.install("m", "--packages", "a", meta=self.catalog)
        write(self.catalog / "modules/a/b/manifest.yaml", manifest("a/b"))
        self.assert_module_rejected("a/b")

    def test_scoped_shared_dependency_cannot_silently_upgrade(self):
        self.install("m", "--packages", "b", meta=self.catalog)
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.12.20.1"))
        self.install("m", "--packages", "a", meta=self.catalog, success=False)
        fixed = self.root / "upgrade.json"
        write(fixed, serialize_plan(build_install_plan(self.catalog, ["a"])))
        self.install("m", "--packages-file", fixed, meta=self.catalog, success=False)

    def test_scoped_single_skill_has_only_selected_links(self):
        plan = self.install("s", "--packages", "sdd")
        self.assertEqual(plan["order"], ["core/foundation/common/markdown", "sdd"])
        home = self.root / "isolated"
        self.assertEqual([p.name for p in (home / ".codex/skills").iterdir()], ["sdd"])
        self.assertFalse([p for p in home.rglob("*") if p.is_symlink() and not p.exists()])
        self.assertEqual(self.install("s", "--packages", "grilling", "--dry-run")["order"],
                         ["core/collaboration/interaction/questioning",
                          "core/collaboration/interaction/grilling", "grilling"])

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
