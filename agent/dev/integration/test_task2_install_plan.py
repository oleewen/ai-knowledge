"""增量任务 2：缺清单预检、不可变预览计划与锁一致性。"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from modules.platform.distribution import resolution
from modules.platform.distribution.installation import Install, managed
from support import install_entry

ROOT = Path(__file__).resolve().parents[3]
SPAN = "[1.0.0, 2.0.0)"
SDD_CLOSURE = [
    "core/foundation/common/filesystem",
    "core/foundation/common/runtime",
    "core/foundation/common/git",
    "core/foundation/common/markdown",
    "core/foundation/common/yaml",
    "sdd",
]


def manifest(name, version="2026.1216.1", deps=None, contract="1.0.0"):
    return json.dumps(dict(schema=2, kind="module", name=name, version=version, contract=contract,
                           dependencies=deps or {}, exports={"api": "src"},
                           distribution={"include": ["src", "manifest.yaml"]}))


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
        self.root = Path(self.tmp.name).resolve()
        self.catalog = self.root / "agent"
        write(self.catalog / "modules/a/manifest.yaml", manifest("a", deps={"b": SPAN}))
        write(self.catalog / "modules/a/src/a.txt", "a\n")
        write(self.catalog / "modules/b/manifest.yaml", manifest("b"))
        write(self.catalog / "modules/b/src/b.txt", "b\n")
        write(self.catalog / "modules/broken/src/x.txt", "orphan\n")

        self.home = self.root / "isolated"
        self.home.mkdir()
        self.store = self.home / ".agents"

    def request(self, *names, meta=None):
        return Install(self.home, meta=meta or self.root, packages=names)

    def install(self, *names, meta=None):
        request = self.request(*names, meta=meta)
        before = snapshot(self.home)
        plan = request.preview()
        self.assertEqual(snapshot(self.home), before)
        request.apply(plan["approval"], gate=lambda repo: repo == request.meta)
        self.assertEqual(managed.read(self.home)["lock"], plan["lock"])
        return [p["name"] for p in plan["lock"]["packages"]]

    def test_scoped_module_only(self):
        name = "core/engineering/common"
        self.assertEqual(self.install(name, meta=ROOT), [name])
        self.assertEqual(list(self.store.rglob("manifest.yaml")), [self.store / "modules" / name / "manifest.yaml"])
        self.assertFalse((self.store / "skills").exists())

    def test_scoped_wrong_root_kind(self):
        for name, kind, wrong in (("a", "module", "skill"), ("sdd", "skill", "module")):
            path = self.catalog / (kind + "s") / name / "manifest.yaml"
            write(path.parent / "src/run", "ok")
            write(path, json.dumps(dict(json.loads(manifest(name)), kind=wrong)))
            with self.assertRaisesRegex(ValueError, "源码身份不符"):
                self.request(name).preview()
            self.assertEqual(snapshot(self.home), [])

    def test_scoped_paths_match_named_closure_and_installed_runtime(self):
        names = ["core/collaboration/interaction/questioning", "core/collaboration/interaction/grilling",
                 "grilling", *SDD_CLOSURE]
        for skill in ("sdd", "grilling"):
            with self.assertRaisesRegex(ValueError, "禁止仓库"):
                Install(self.home, external=ROOT / "agent/skills" / skill).preview()
        self.assertEqual(snapshot(self.home), [])
        plan = self.request("sdd", "grilling", "sdd", meta=ROOT).preview()
        self.assertEqual(self.install("sdd", "grilling", meta=ROOT), names)
        self.assertEqual(managed.read(self.home)["lock"], plan["lock"])
        store = self.store
        self.assertEqual({p.parent.relative_to(store).as_posix() for p in store.rglob("manifest.yaml")},
                         {p["kind"] + "s/" + p["name"] for p in plan["lock"]["packages"]})
        self.assertTrue((store / "modules" / names[0] / "contract.md").is_file())
        subprocess.run([sys.executable, "-B", "-I", "-c",
                        "import sys; sys.path.insert(0, sys.argv[1]); "
                        "from modules.core.foundation.common.markdown import is_paragraph_line; "
                        "assert is_paragraph_line(b'hello')", str(store)], cwd=self.root, check=True)

    def test_scoped_contracts_install_includes_writing_dependency(self):
        module = "core/engineering/contracts"
        plan = self.install(module, meta=ROOT)
        self.assertEqual(plan, ["core/foundation/common/markdown", "core/writing", module])
        store = self.root / "isolated/.agents/modules"
        for relative in ("CONVENTIONS.md", "git.md"):
            self.assertEqual((store / module / relative).read_bytes(),
                             (ROOT / "agent/modules" / module / relative).read_bytes())
        self.assertTrue((store / "core/writing/contracts/documents/markdown.md").is_file())

    def test_scoped_preserve_unselected_version(self):
        self.install("b")
        original = managed.read(self.home)["lock"]["packages"][0]
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.1220.1"))
        write(self.catalog / "modules/d/manifest.yaml", manifest("d"))
        write(self.catalog / "modules/d/src/run", "ok")
        self.install("d")
        state = managed.read(self.home)
        lock = (self.home / managed.LOCK).read_bytes()
        self.assertIn(original, state["lock"]["packages"])
        self.assertEqual((self.store / "modules/b/manifest.yaml").read_text(), manifest("b"))
        self.assertEqual(json.loads(lock), state["lock"])
        self.assertEqual({p["name"]: p["version"] for p in state["lock"]["packages"]},
                         {"b": "2026.1216.1", "d": "2026.1216.1"})
        self.assertEqual(state["lock_sha256"], hashlib.sha256(lock).hexdigest())

    def replay(self, raw):
        source = self.request("a").source()
        context = {k: source.plan.lock[k] for k in ("source", "snapshot", "platform")}
        return resolution.replay(raw, source.candidates, roots={("module", "a"): None}, **context)

    def test_scoped_frozen_plan_and_lock(self):
        plan = self.request("a").preview()
        lock = plan["lock"]
        self.assertEqual(self.replay(resolution.dump_lock(lock)), lock)
        rows = lock["packages"]
        for changed in (rows[::-1], rows * 2, [dict(rows[0], version="2026.1217.1"), rows[1]]):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.replay(json.dumps(dict(lock, packages=changed)))
            self.assertEqual(snapshot(self.home), [])
        self.install("a")
        self.assertEqual((self.home / managed.LOCK).read_bytes(), resolution.dump_lock(lock))

    def test_scoped_dependency_errors_are_zero_write(self):
        for dep, spec, error in (("absent", SPAN, ValueError), ("b", "[2.0.0, 3.0.0)", resolution.PackageResolveError),
                                 ("a", SPAN, resolution.PackageResolveError)):
            write(self.catalog / "modules/a/manifest.yaml", manifest("a", deps={dep: spec}))
            with self.subTest(dep=dep), self.assertRaises(error):
                self.request("a").preview()
            self.assertEqual(snapshot(self.home), [])

    def test_scoped_environment_names(self):
        from unittest.mock import patch
        with patch.dict(os.environ, AGENT_INSTALL_PACKAGES="missing"):
            self.assertEqual(self.install("a"), ["b", "a"])

    def test_scoped_upgrade_respects_installed_dependent(self):
        self.install("a")
        before = snapshot(self.home)
        write(self.catalog / "modules/a/manifest.yaml", manifest("a"))
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.1220.1", contract="2.0.0"))
        with self.assertRaisesRegex(resolution.PackageResolveError, "module:a -> module:b"):
            self.request("b").preview()
        self.assertEqual(snapshot(self.home), before)

    def check_overlap(self, first, second):
        for name in ("a", "a/b"):
            write(self.catalog / "modules" / name / "manifest.yaml", manifest(name))
            write(self.catalog / "modules" / name / "src/run", name)
        self.install(first)
        before = snapshot(self.home)
        with self.subTest(stage="api"), self.assertRaises(ValueError):
            self.request(second).preview()
        self.assertEqual(snapshot(self.home), before)
        result = install_entry(self.root, self.home, "preview", "--packages", second)
        self.assertEqual(snapshot(self.home), before)
        self.assertNotEqual(result.returncode, 0)

    def test_scoped_parent_cannot_replace_installed_child(self):
        self.check_overlap("a/b", "a")

    def test_scoped_child_cannot_modify_installed_parent(self):
        self.check_overlap("a", "a/b")

    def test_scoped_shared_dependency_cannot_silently_upgrade(self):
        self.install("b")
        before = snapshot(self.home)
        request = self.request("a")
        approval = request.preview()["approval"]
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.1220.1"))
        change = request.preview()["versions"]["module:b"]
        self.assertEqual((change["before"], change["after"]), ("2026.1216.1", "2026.1220.1"))
        with self.assertRaisesRegex(ValueError, "计划已变化"):
            request.apply(approval, gate=lambda _: True)
        self.assertEqual(snapshot(self.home), before)

    def test_scoped_single_skill_has_only_selected_links(self):
        self.assertEqual(self.install("sdd", meta=ROOT), SDD_CLOSURE)
        links = self.home / ".codex/skills"
        self.assertEqual([p.name for p in links.iterdir()], ["sdd"])
        result = subprocess.run([sys.executable, "-IB", links / "sdd/scripts/sdd.py", "--help"],
                                cwd=self.home, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("single-claim", result.stdout)
        self.assertFalse([p for p in self.home.rglob("*") if p.is_symlink() and not p.exists()])
        plan = self.request("grilling", meta=ROOT).preview()
        self.assertEqual([p["name"] for p in plan["lock"]["packages"]],
                         ["core/collaboration/interaction/questioning", "core/collaboration/interaction/grilling",
                          "grilling", *SDD_CLOSURE])

    def test_manifest_and_artifact_digests_are_checked_separately(self):
        request = self.request("b")
        plan = request.preview()
        item = plan["lock"]["packages"][0]
        for key in ("manifest_sha256", "artifact_sha256"):
            self.assertEqual(len(item[key]), 64)
        self.assertNotEqual(item["manifest_sha256"], item["artifact_sha256"])
        write(self.catalog / "modules/b/manifest.yaml", manifest("b") + "\n# changed\n")
        self.assertNotEqual(request.preview()["lock"]["packages"][0]["manifest_sha256"], item["manifest_sha256"])
        with self.assertRaisesRegex(ValueError, "计划已变化"):
            request.apply(plan["approval"], gate=lambda _: True)
        self.assertEqual(snapshot(self.home), [])

    def test_missing_root_or_dependency_manifest_fails_before_any_target_write(self):
        write(self.catalog / "modules/c/manifest.yaml", manifest("c", deps={"missing": SPAN}))
        write(self.catalog / "modules/c/src/run", "ok")
        for name, needle in (("missing", "missing"), ("c", "missing"), ("broken", "broken")):
            with self.assertRaisesRegex(ValueError, needle):
                self.request(name).preview()
            self.assertEqual(snapshot(self.home), [])

    def test_group_navigation_without_manifest_is_not_an_error(self):
        self.assertFalse((self.catalog / "modules/manifest.yaml").exists())
        self.assertEqual(self.install("a"), ["b", "a"])

    def test_preview_plan_fixes_version_source_target_manifest_and_artifact_digests(self):
        plan = self.request("a").preview()
        self.assertEqual(plan["source"], str(self.catalog))
        self.assertEqual(plan["target"], str(self.home))
        self.assertIn(".agents/modules/b/src/b.txt", plan["changes"])
        self.assertEqual([p["name"] for p in plan["lock"]["packages"]], ["b", "a"])
        for row in plan["lock"]["packages"]:
            self.assertEqual(row["version"], "2026.1216.1")
            for key in ("manifest_sha256", "artifact_sha256"):
                self.assertRegex(row[key], "^[a-f0-9]{64}$")

    def test_artifact_change_after_preview_is_rejected(self):
        request = self.request("a")
        plan = request.preview()
        write(self.catalog / "modules/a/src/a.txt", "changed")
        old, new = [p["lock"]["packages"][1] for p in (plan, request.preview())]
        self.assertEqual(old["manifest_sha256"], new["manifest_sha256"])
        self.assertNotEqual(old["artifact_sha256"], new["artifact_sha256"])
        with self.assertRaisesRegex(ValueError, "计划已变化"):
            request.apply(plan["approval"], gate=lambda _: True)
        self.assertEqual(snapshot(self.home), [])

    def test_lock_mismatch_is_zero_write_and_explicit_update_resolves_new_plan(self):
        lock = self.request("a").preview()["lock"]
        lock["packages"][0]["artifact_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "missing or changed release"):
            self.replay(resolution.dump_lock(lock))
        self.assertEqual(snapshot(self.home), [])
        write(self.catalog / "modules/a/src/a.txt", "updated")
        new = self.request("a").preview()["lock"]
        self.assertNotEqual(new["packages"][1]["artifact_sha256"], lock["packages"][1]["artifact_sha256"])

    def test_lock_round_trip_preserves_exact_selection(self):
        plan = self.request("a").preview()
        path = self.root / "manifest.lock"
        path.write_bytes(resolution.dump_lock(plan["lock"]))
        self.assertEqual(self.replay(path.read_bytes()), plan["lock"])

    def test_actual_install_entry_rejects_missing_manifest_before_target_write(self):
        write(self.store / "keep.txt", "keep")
        before = snapshot(self.home)
        result = install_entry(self.root, self.home, "preview", "--packages", "missing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing", result.stderr)
        self.assertEqual(snapshot(self.home), before)

    def test_actual_preview_plan_execute_and_post_preview_change_rejection(self):
        def invoke(action, *args):
            return install_entry(self.root, self.home, action, "--packages", "a", *args)

        result = invoke("preview")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("artifact_sha256", result.stdout)
        self.assertEqual(snapshot(self.home), [])
        result = invoke("apply", "--approve", json.loads(result.stdout)["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.store / "modules/a/src/a.txt").is_file())
        self.assertTrue((self.home / managed.LOCK).is_file())
        result = invoke("preview")
        before = snapshot(self.home)
        write(self.catalog / "modules/a/src/a.txt", "after-preview")
        result = invoke("apply", "--approve", json.loads(result.stdout)["approval"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("须重新预览", result.stderr)
        self.assertEqual(snapshot(self.home), before)


if __name__ == "__main__":
    unittest.main()
