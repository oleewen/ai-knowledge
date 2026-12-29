"""任务 11：升级与回退。

单包升级不改知识库发布标记，也不改四层 DESIGN.md 的 version。
复制、第二包写入、锁更新失败时，目标字节与清单摘要回到写入前。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from modules.core.foundation.common.filesystem import transaction as tx
from modules.platform.distribution import resolution
from modules.platform.distribution.installation import official, managed
from release_support import ReleaseFixture, REPO, SPAN, _snapshot, _sha


PUBLISH_MARKER = "docs-publish: version 2026.12.15"
LAYERS = ("application", "system", "solution", "company")
ENTRY = REPO / "agent/skills/agent-upgrade/scripts/upgrade.py"


def _design(layer: str) -> str:
    return f"version: 2026.12.15\nlayer: {layer}\n"


class Cutover11Tests(ReleaseFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.home = self.root / "home"
        self.home.mkdir()
        self.kb = self.root / "kb"
        self.plant_designs(self.kb)
        self._commit_kb(self.kb)
        self.marker = self._git_log(self.kb)
        self.assertEqual(self.marker.strip(), PUBLISH_MARKER)
        self.history = _snapshot(self.kb)

    def tearDown(self):
        self.assertEqual(self._git_log(self.kb), self.marker)
        self.assertEqual(_snapshot(self.kb), self.history)
        self.assert_designs_unchanged(self.kb)

    def plant_designs(self, root: Path) -> None:
        for layer in LAYERS:
            path = root / layer / "DESIGN.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_design(layer), encoding="utf-8", newline="\n")

    def assert_designs_unchanged(self, root: Path) -> None:
        for layer in LAYERS:
            text = (root / layer / "DESIGN.md").read_text(encoding="utf-8")
            self.assertIn("version: 2026.12.15\n", text)
            self.assertNotIn("2026.12.16", text)
            self.assertEqual(text, _design(layer))

    def prepare(self, joint=False):
        self.package("beta", "2026.1215.1")
        self.package("alpha", "2026.1215.1", {"beta": SPAN})
        self.commit(self.repo)
        old = self.plan("module:alpha", "2026.1215.1", record=True)
        args = dict(version=old["version"])
        approval = official.install(self.home, **args)["approval"]
        official.install(self.home, approval=approval, **args)
        self.assertEqual(managed.read(self.home)["lock"], old["lock"])
        if joint:
            self.package("beta", "2026.1215.2", contract="2.0.0")
        self.package("alpha", "2026.1216.1", {"beta": "[2.0.0, 3.0.0)" if joint else SPAN})
        self.commit(self.repo)
        self.new = self.plan("module:alpha", "2026.1216.1", record=True)
        self.index = resolution.official.Index()
        self.before = _snapshot(self.home)
        self.mtimes = {p: p.stat().st_mtime_ns for p in self.home.rglob("*") if p.is_file()}

    def invoke(self, action, *args, entry=ENTRY):
        return subprocess.run([sys.executable, "-IB", entry, action, "--source-kind", "repo",
                               "--store", self.home, "--source", self.index.source,
                               "--packages", "alpha", *args],
                              cwd=self.kb, capture_output=True, text=True)

    def preview(self):
        result = self.invoke("preview")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_snapshot(self.home), self.before)
        plan = json.loads(result.stdout)
        expected = dict(self.new["lock"], snapshot="upgrade")
        digest = _sha(resolution.dump_lock(expected))
        self.assertEqual(plan["lock"], dict(expected, snapshot="upgrade/" + digest))
        self.assertEqual([row["name"] for row in plan["lock"]["packages"]], ["beta", "alpha"])
        for row in plan["lock"]["packages"]:
            self.assertEqual(row["artifact_sha256"], _sha((self.origin / resolution.official.artifact(row)).read_bytes()))
        return plan

    def test_single_package_upgrade_keeps_publish_marker_and_design_version(self):
        self.prepare()
        plan = self.preview()
        self.assertEqual(list(plan["changes"]), ["module:alpha"])
        self.assertEqual(plan["changes"]["module:alpha"]["after"], "2026.1216.1")

    def test_selected_higher_version_is_a_change(self):
        self.prepare(joint=True)
        plan = self.preview()
        self.assertEqual(set(plan["changes"]), {"module:beta", "module:alpha"})
        self.assertEqual(plan["changes"]["module:beta"]["after"], "2026.1215.2")

    def test_unresolved_graph_raises_and_writes_nothing(self):
        self.package("a", "2026.1215.1", {"b": SPAN})
        self.package("b", "2026.1215.1", {"a": SPAN})
        self.commit(self.repo)
        before = _snapshot(self.root)
        with self.assertRaises(resolution.PackageResolveError) as caught:
            self.plan("module:a", "2026.1215.1")
        self.assertEqual(caught.exception.chain, "a -> b -> a")
        self.assertEqual(str(caught.exception), "a -> b -> a")
        self.assertEqual(_snapshot(self.root), before)

    def switch(self, stop, exception=OSError, edit=False):
        from modules.platform.distribution.installation import artifacts
        ctx, pool, tools = official.catalog(self.index, self.index.select(self.new["version"]))
        lock = resolution.replay(resolution.dump_lock(self.new["lock"]), pool, **ctx)
        source = managed.Source(resolution.Plan(lock, {}, ()), pool, artifacts.unpack, cli=tools)
        preview = managed.preview(self.home, source)

        def interrupt(path):
            if path == stop:
                if edit:
                    alpha = self.home / ".agents/modules/alpha/run"
                    alpha.rename(self.root / "activated")
                    alpha.write_bytes(b"external")
                raise exception(path)

        managed.apply(self.home, source, preview.digest, checkpoint=interrupt)

    def assert_rollback(self, stop):
        self.prepare(joint=True)
        with self.assertRaisesRegex(OSError, stop):
            self.switch(stop)
        self.assertEqual(_snapshot(self.home), self.before)
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.mtimes}, self.mtimes)
        self.assertEqual(managed.read(self.home)["lock"], self.index.select("2026.1215.1")[1])

    def test_copy_inject_keeps_package_bytes_and_manifest_digest(self):
        self.assert_rollback(".agents/modules/alpha/run")

    def test_second_write_inject_restores_files_and_lock(self):
        self.assert_rollback(".agents/modules/beta/run")

    def test_failed_switch_preserves_external_edit_and_restores_other_package(self):
        self.prepare(joint=True)
        with self.assertRaisesRegex(tx.Conflict, "alpha/run"):
            self.switch(managed.LOCK, edit=True)
        alpha = self.home / ".agents/modules/alpha/run"
        beta = self.home / ".agents/modules/beta/run"
        self.assertEqual(alpha.read_bytes(), b"external")
        # 整批恢复预检先停止。第三方改动移走、原激活文件复原后才允许恢复。
        self.assertTrue(tx.pending(self.home))
        self.assertEqual(beta.read_text(), "beta2026.1215.2")
        with self.assertRaisesRegex(tx.Conflict, "alpha/run"):
            tx.recover(self.home)
        self.assertEqual(alpha.read_bytes(), b"external")
        alpha.rename(self.root / "external")
        (self.root / "activated").rename(alpha)
        self.assertTrue(tx.recover(self.home))
        self.assertEqual(_snapshot(self.home), self.before)
        self.assertEqual((self.root / "external").read_bytes(), b"external")

    def test_lock_inject_restores_files_and_lock_digest(self):
        self.assert_rollback(managed.LOCK)

    def test_upgrade_entry_failure_restores_records_and_package_bytes(self):
        import runpy
        from contextlib import redirect_stderr
        from io import StringIO
        from unittest.mock import patch

        self.prepare(joint=True)
        plan = self.preview()
        apply = managed.apply
        argv = [str(ENTRY), "apply", "--source-kind", "repo", "--store", str(self.home),
                "--source", self.index.source, "--packages", "alpha", "--approve", plan["approval"]]
        for stop in (managed.LOCK, managed.STATE):
            def checkpoint(path):
                if path == stop:
                    raise OSError("injected " + path)

            def interrupt(*args):
                return apply(*args, checkpoint=checkpoint)

            with self.subTest(stop=stop):
                errors = StringIO()
                with patch.object(sys, "argv", argv), patch.object(managed, "apply", interrupt), redirect_stderr(errors):
                    with self.assertRaises(SystemExit) as exit_status:
                        runpy.run_path(str(ENTRY), run_name="__main__")
                self.assertEqual(exit_status.exception.code, 1)
                self.assertIn("injected " + stop, errors.getvalue())
                self.assertEqual(_snapshot(self.home), self.before)
                self.assertEqual({p: p.stat().st_mtime_ns for p in self.mtimes}, self.mtimes)

    def test_verified_switch_replaces_packages_without_touching_design_version(self):
        self.prepare(joint=True)
        plan = self.preview()
        result = self.invoke("apply", "--approve", plan["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".agents/modules/alpha/run").read_text(), "alpha2026.1216.1")
        self.assertEqual((self.home / ".agents/modules/beta/run").read_text(), "beta2026.1215.2")
        self.assertEqual((self.home / managed.LOCK).read_bytes(), resolution.dump_lock(plan["lock"]))
        self.assertEqual(managed.read(self.home)["lock"], plan["lock"])
        self.assertNotEqual(_snapshot(self.home), self.before)

    def test_digest_mismatch_does_not_replace_targets(self):
        self.prepare()
        approval = self.preview()["approval"]
        (self.origin / "releases/2026.1216.1/alpha").write_bytes(b"tampered")
        self.commit(self.origin)
        result = self.invoke("apply", "--approve", approval)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("制品摘要不符", result.stderr)
        self.assertEqual(_snapshot(self.home), self.before)
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.mtimes}, self.mtimes)

    def test_source_plan_keeps_marker_and_does_not_publish(self):
        self.prepare()
        before = _snapshot(self.origin)
        self.assertEqual(list(self.preview()["changes"]), ["module:alpha"])
        self.assertEqual(_snapshot(self.origin), before)
        self.assertNotIn("docs-publish: version 2026.12.16", self._git_log(self.kb))

    def test_package_plan_without_module_stops_before_write(self):
        self.prepare()
        entry = self.root / "isolated/skills/agent-upgrade/scripts/upgrade.py"
        entry.parent.mkdir(parents=True)
        shutil.copyfile(ENTRY, entry)
        result = self.invoke("preview", entry=entry)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No module named 'modules'", result.stderr)
        self.assertEqual(_snapshot(self.home), self.before)
        self.assertFalse((self.root / "isolated/modules").exists())

    def blocked_backup(self, relative):
        from unittest.mock import patch

        self.prepare(joint=True)
        original = shutil.copy2

        def copy(path, *args, **kwargs):
            if path == self.home / relative:
                raise PermissionError(relative)
            return original(path, *args, **kwargs)

        with patch.object(shutil, "copy2", copy), self.assertRaisesRegex(PermissionError, relative):
            self.switch(managed.LOCK)
        self.assertEqual(_snapshot(self.home), self.before)
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.mtimes}, self.mtimes)
        self.assertFalse(tx.pending(self.home))

    def test_backup_failure_with_second_write_keeps_original_bytes(self):
        self.blocked_backup(".agents/modules/alpha/run")

    def test_lock_backup_failure_with_lock_inject_keeps_lock(self):
        self.blocked_backup(managed.LOCK)

    def test_restore_keeps_existing_file_when_backup_missing_and_deletes_only_new_paths(self):
        for name in ("alpha", "manifest.lock"):
            (self.home / name).write_text("original")
        before = _snapshot(self.home)
        changes = {name: tx.File(b"new") for name in ("alpha", "manifest.lock", "created")}

        def stop(path):
            if path == "created":
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            tx.commit(self.home, changes, tx.snapshot(self.home, changes), checkpoint=stop)
        journal = self.home / ".filesystem-transaction"
        for name in ("old-0", "old-1"):
            (journal / name).rename(self.root / name)
        interrupted = _snapshot(self.home)
        with self.assertRaises(tx.Conflict):
            tx.recover(self.home)
        self.assertEqual(_snapshot(self.home), interrupted)
        for name in ("old-0", "old-1"):
            (self.root / name).rename(journal / name)
        self.assertTrue(tx.recover(self.home))
        self.assertEqual(_snapshot(self.home), before)
        self.assertFalse((self.home / "created").exists())

    def test_isolated_compat_diagnostic_matches_legacy(self):
        agent = self.root / "agent"
        shutil.copytree(REPO / "agent/modules", agent / "modules",
                        ignore=shutil.ignore_patterns("tests", "dev", "__pycache__"))
        tools = REPO / "agent/dev/tooling/tools"
        validation = agent / "modules/knowledge/instance/cli/scripts/knowledge_validation"
        if not validation.exists():
            shutil.copytree(tools / "knowledge_validation", validation)
        doc = self.root / "project/docs"
        doc.mkdir(parents=True)
        def diagnostic(entry):
            return subprocess.run([sys.executable, "-B", str(entry), "--doc", str(doc),
                                   "--diagnostic"], capture_output=True, text=True, cwd=doc)
        result = diagnostic(agent / "modules/knowledge/distribution/upgrade-compat.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["can_advance_version"])
        legacy = diagnostic(tools / "upgrade-compat.py")
        self.assertEqual(legacy.returncode, 0, legacy.stderr)
        self.assertEqual(json.loads(legacy.stdout)["status"], json.loads(result.stdout)["status"])

    def test_package_plan_entry_stops_before_scan_and_apply(self):
        self.prepare()
        plan = self.preview()
        self.assertFalse(plan["written"])
        self.assertFalse((self.kb / ".docs-init").exists())
        installed = self.root / "isolated"
        from support import isolated_install
        installed.mkdir()
        result = isolated_install(REPO, installed, "agent-upgrade")
        self.assertEqual(result.returncode, 0, result.stderr)
        entry = installed / ".agents/skills/agent-upgrade/scripts/upgrade.py"
        preview = self.invoke("preview", entry=entry)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout), plan)
        self.assertEqual(_snapshot(self.home), self.before)
        result = self.invoke("apply", "--approve", plan["approval"], entry=entry)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(managed.read(self.home)["lock"], plan["lock"])
        lock = self.root / "upgrade.lock"
        lock.write_bytes(resolution.dump_lock(plan["lock"]))
        self.assertEqual(official.install(self.home, lockfile=lock)["changes"], [])
        api = installed / ".agents/modules/platform/distribution/resolution/v2.py"
        api.rename(self.root / "hidden-api")
        missing = self.invoke("preview", entry=entry)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("v2", missing.stderr)

    def _commit_kb(self, kb: Path) -> None:
        env = os.environ.copy()
        env.update(
            {
                "GIT_AUTHOR_NAME": "cutover",
                "GIT_AUTHOR_EMAIL": "cutover@example.com",
                "GIT_COMMITTER_NAME": "cutover",
                "GIT_COMMITTER_EMAIL": "cutover@example.com",
            }
        )
        subprocess.run(["git", "init", "-q"], cwd=kb, check=True, env=env)
        subprocess.run(["git", "add", "."], cwd=kb, check=True, env=env)
        subprocess.run(
            ["git", "-c", "user.name=cutover", "-c", "user.email=cutover@example.com", "commit", "-qm", PUBLISH_MARKER],
            cwd=kb,
            check=True,
            env=env,
        )

    def _git_log(self, kb: Path) -> str:
        result = subprocess.run(
            ["git", "-C", str(kb), "log", "--format=%s"],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout
