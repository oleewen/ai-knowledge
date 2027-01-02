import hashlib
import json
import os
import subprocess
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from delivery import test_acceptance
from tickets.test_tickets import CLI


class Archive(unittest.TestCase):
    ticket = test_acceptance.Acceptance.ticket
    record = test_acceptance.Acceptance.record
    write = test_acceptance.Acceptance.write
    snapshot = test_acceptance.Acceptance.snapshot

    def setUp(self):
        test_acceptance.Acceptance.setUp(self)
        timing = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, SDD_TIMING_DB=os.path.join(timing, "timing.db")))
        self.path, self.evidence = self.record("01")
        self.target = self.root / "archive" / self.feature.name
        env = patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context))
        env.start()
        self.addCleanup(env.stop)

    def archive(self, *flags, fail=False):
        before = self.snapshot()
        result = subprocess.run([sys.executable, "-B", CLI, "archive", self.feature,
                                 "--root", self.feature.parent, *flags], capture_output=True, text=True,
                                cwd=getattr(self, "workspace", None))
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["ok"], not fail)
        if fail or "--apply" not in flags:
            self.assertEqual(before, self.snapshot())
        return data

    def test_checklist_preflight_is_read_only(self):
        from shutil import copytree
        from scripts.lib.archive import preflight_checklist
        from scripts.lib.ownership import locked

        sources = [self.feature] + [copytree(self.feature, self.root / f"spec-{n}") for n in range(2, 5)]
        items = [(src, self.root / "archive" / src.name, self.context) for src in sources]
        retained = self.root / "retained"
        retained.mkdir()
        (retained / "proof").write_text("unique")
        before = self.snapshot()
        results = preflight_checklist(items)
        self.assertEqual(json.loads(json.dumps(results)), results)
        self.assertEqual([row["state"] for row in results], ["completed"] * 4)
        self.assertEqual([row["target"] for row in results], [str(dst) for _, dst, _ in items])
        self.assertFalse(self.target.parent.exists())
        with locked(sources[3]), self.assertRaisesRegex(ValueError, "正在写入.*spec-4"):
            preflight_checklist(items)
        conflict = items[2][1]
        conflict.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "归档目标冲突.*spec-3"):
            preflight_checklist(items)
        self.assertEqual(list(conflict.parent.iterdir()), [conflict])
        self.assertTrue(all(src.is_dir() for src in sources))
        self.assertEqual(before, self.snapshot())

    def test_checklist_preflight_requires_current_evidence(self):
        from scripts.lib.archive import preflight_checklist

        before = self.snapshot()
        for context in (None, dict(self.context, version="later"), dict(self.context, published_issues=[])):
            with self.subTest(context=context), self.assertRaisesRegex(ValueError, "spec-demo"):
                preflight_checklist([(self.feature, self.target, context)])
        with self.assertRaisesRegex(ValueError, "清单路径"):
            preflight_checklist([(self.feature, self.target.parent / "other", self.context)])
        self.assertEqual(before, self.snapshot())

        def changed_during_preview():
            yield self.feature, self.target, self.context
            (self.feature / "proof").write_text("late evidence")

        with self.assertRaisesRegex(ValueError, "spec-demo"):
            preflight_checklist(changed_during_preview())
        self.assertFalse(self.target.parent.exists())

    def delivery(self, result, basis):
        record = dict(stage="delivery", version=self.context["version"], dependencies={"scope": "local"},
                      result=result, basis=basis if isinstance(basis, list) else [basis],
                      body="approved archive")
        task = ["--task", self.task] if hasattr(self, "task") else ["--new", "closeout"]
        output = subprocess.check_output(
            [sys.executable, "-B", CLI, "evidence-append", "--workspace", self.root, *task],
            cwd=self.root, input=json.dumps(record), text=True)
        receipt = json.loads(output)
        self.task = receipt["task"]
        return receipt

    def checklist(self, *, before=None, receipt_kind=None):
        from shutil import copytree
        from scripts.lib.archive import preflight_checklist

        parent = self.feature.parent
        sources = [self.feature] + [copytree(self.feature, parent / f"spec-{n}") for n in range(2, 5)]
        (sources[0] / "a.md").write_bytes(b"[B](../spec-2/spec.md)\r\n")
        (sources[1] / "b.md").write_bytes(b"[A](../spec-demo/spec.md)\r\n")
        (parent / "external").write_bytes(b"outside")
        (sources[1] / "ref.md").write_text("[outside](../external)")
        items = [(src, parent / "archive" / src.name, self.context) for src in sources]
        rows = preflight_checklist(items)
        if before is not None:
            self.delivery("pending", ["merge", "push"])
            for action in before:
                self.delivery("progress", action)
        kind = receipt_kind or ("pending" if before is None else "progress")
        receipt = self.delivery(kind, [json.dumps(rows), *getattr(self, "resources", [])])
        self.workspace = self.root
        self.scope = dict(workspace=str(self.root), task=self.task, sequence=receipt["sequence"])
        self.pending = self.root / ".sdd" / "evidence" / self.task / f'{receipt["sequence"]:08d}.md'
        self.context["archive_receipt"] = hashlib.sha256(self.pending.read_bytes()).hexdigest()
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(self.context)
        os.environ["SDD_ARCHIVE_TASK"] = json.dumps(self.scope)
        return sources

    def prepare_cleanup(self, *, unmerged=False, empty=False):
        from pathlib import Path
        from scripts.lib.recovery.baseline import checkout, git
        from scripts.lib.workspace import snapshot

        git(self.root, "init", "-b", "delivery")
        commit = ("-c", "user.name=test", "-c", "user.email=test@example.org",
                  "commit", "--allow-empty", "-m", "sample")
        (self.root / ".git/info/exclude").write_text("/spec-*\n/archive/\n/external\n/.sdd/\n")
        (self.root / "policy").write_text("original")
        git(self.root, "add", "policy")
        git(self.root, *commit)
        version = git(self.root, "rev-parse", "HEAD")
        self.context["version"] = version
        self.write(self.path, dict(self.evidence, version=version))
        if empty:
            self.resources = ["[]"]
            self.sources = self.checklist()
            return
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tree = Path(tmp.name).resolve() / "worker"
        git(self.root, "worktree", "add", "-b", "worker", str(self.tree))
        git(self.root, "branch", "other")
        if unmerged:
            git(self.tree, *commit)
        (self.feature / ".sdd-owner").write_text("null")
        self.writer = self.tree / ".sdd-writer"
        self.writer.write_text("null")
        resource = dict(source=str(self.feature), tree=str(self.tree), identity=checkout(self.tree),
                        writer=snapshot(self.writer), head=git(self.tree, "rev-parse", "HEAD"),
                        ref=snapshot(self.root / ".git/refs/heads/worker"))
        self.resources = [json.dumps([resource])]
        self.sources = self.checklist()

    def finish_archives(self):
        for self.feature in self.sources:
            result = self.archive("--apply")
            self.delivery("progress", result["target"])

    def cleanup(self):
        from contextlib import chdir
        from scripts.lib.cleanup import cleanup_checklist

        with chdir(self.root):
            return cleanup_checklist()

    def complete(self, *, fail=False):
        data = dict(stage="delivery", version=self.context["version"], dependencies={"scope": "local"},
                    result="completed", basis=["verified"], body="approved archive")
        result = subprocess.run([sys.executable, "-B", CLI, "evidence-append", "--workspace",
                                 self.root, "--task", self.task],
                                cwd=self.root, input=json.dumps(data), text=True, capture_output=True)
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        return json.loads(result.stdout)

    def test_completion_requires_archive_and_cleanup_receipts(self):
        self.prepare_cleanup()
        self.complete(fail=True)
        self.finish_archives()
        self.complete(fail=True)
        self.assertTrue(self.tree.exists())
        self.cleanup()
        with patch.dict(os.environ, SDD_ARCHIVE_TASK="{}"):
            self.complete(fail=True)
        with patch.dict(os.environ):
            del os.environ["SDD_ARCHIVE_TASK"]
            self.complete(fail=True)
        with patch.dict(os.environ, SDD_ARCHIVE_TASK=json.dumps(dict(self.scope, task="other"))):
            self.complete(fail=True)
        self.assertTrue(self.complete()["written"])
        self.assertFalse(self.complete()["written"])

    def test_archived_batch_without_resources_still_checks_materials(self):
        self.resources = ["[]"]
        self.sources = self.checklist()
        self.finish_archives()
        self.assertEqual(self.cleanup()["state"], "cleaned")
        (self.target / "new").write_text("changed")
        self.complete(fail=True)

    def test_cleanup_only_after_full_batch(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        with self.assertRaisesRegex(ValueError, "全批"):
            self.cleanup()
        self.assertTrue(self.writer.exists())
        self.finish_archives()
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertFalse(self.tree.exists())
        self.assertFalse(any(src.exists() for src in self.sources))
        self.assertEqual((self.target / ".sdd-owner").read_text(), "null")
        self.assertEqual(git(self.root, "branch", "--format=%(refname:short)").splitlines(),
                         ["delivery", "other"])

    def test_cleanup_resume_after_branch_failure(self):
        from scripts.lib.recovery.baseline import git
        from scripts.lib.evidence_core.stage import read_records

        self.prepare_cleanup()
        self.finish_archives()
        lock = self.root / ".git/refs/heads/worker.lock"
        lock.touch()
        with self.assertRaises(ValueError):
            self.cleanup()
        self.assertFalse(self.tree.exists())
        records, gap = read_records(self.pending.parent)
        self.assertFalse(gap)
        self.assertEqual(records[-1]["result"], "failed")
        self.assertIn("已归档待清理", records[-1]["body"])
        lock.unlink()
        self.tree.mkdir()
        with self.assertRaisesRegex(ValueError, "重建"):
            self.cleanup()
        self.tree.rmdir()
        git(self.root, "worktree", "add", str(self.tree.parent / "new"), "worker")
        with self.assertRaisesRegex(ValueError, "检出"):
            self.cleanup()
        git(self.root, "worktree", "remove", str(self.tree.parent / "new"))
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertEqual(self.cleanup()["state"], "cleaned")
        records, _ = read_records(self.pending.parent)
        self.assertEqual([r["basis"] for r in records if r["result"] == "progress"],
                         [[str(self.root / "archive" / src.name)] for src in self.sources]
                         + [["writer", str(self.writer)], ["tree", str(self.tree)], ["branch", "worker"]])
        self.assertFalse(any(src.exists() for src in self.sources))

    def test_cleanup_protects_release_materials_and_locks(self):
        from scripts.lib.workspace import locked

        self.prepare_cleanup()
        self.finish_archives()
        for location in (self.target, self.tree):
            with locked(location), self.assertRaisesRegex(ValueError, "正在写入"):
                self.cleanup()
        for name in ("external", "unique"):
            material = self.tree / name
            material.write_text("keep")
            with self.assertRaisesRegex(ValueError, "遗留材料"):
                self.cleanup()
            self.assertEqual(material.read_text(), "keep")
            material.unlink()
        self.writer.write_text("null\n")
        with self.assertRaisesRegex(ValueError, "释放标记"):
            self.cleanup()
        self.assertTrue(self.writer.exists())
        (self.target / ".sdd-owner").write_text("null\n")
        with self.assertRaisesRegex(ValueError, "归档材料变化"):
            self.cleanup()
        self.assertFalse(any(src.exists() for src in self.sources))

    def test_cleanup_rejects_unmerged(self):
        self.prepare_cleanup(unmerged=True)
        self.finish_archives()
        with self.assertRaisesRegex(ValueError, "merge-base"):
            self.cleanup()
        self.assertTrue(self.writer.exists())

    def test_cleanup_rechecks_version_even_after_removal(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        self.finish_archives()
        self.cleanup()
        git(self.root, "-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "-m", "later")
        with self.assertRaisesRegex(ValueError, "交付版本"):
            self.cleanup()

    def recover_after_lock_failure(self):
        from scripts.lib.evidence_core.stage import read_records
        from scripts.lib.workspace import locked

        with locked(self.target), self.assertRaisesRegex(ValueError, "正在写入"):
            self.cleanup()
        failed, _ = read_records(self.pending.parent)
        self.assertEqual(failed[-1]["result"], "failed")
        self.complete(fail=True)
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertTrue(self.complete()["written"])
        records, gap = read_records(self.pending.parent)
        self.assertFalse(gap)
        self.assertEqual(records[:len(failed)], failed)
        self.assertEqual([r["result"] for r in records[len(failed):]], ["progress", "completed"])

    def test_empty_cleanup_recovers_after_archive_lock_failure(self):
        self.prepare_cleanup(empty=True)
        self.finish_archives()
        self.recover_after_lock_failure()

    def test_removed_resources_recover_after_archive_lock_failure(self):
        self.prepare_cleanup()
        self.finish_archives()
        self.cleanup()
        self.recover_after_lock_failure()
        self.assertFalse(self.tree.exists())

    def replace_source_repository(self):
        from scripts.lib.recovery.baseline import git

        parent = self.root / ".sdd"
        parent.mkdir()
        self.path = parent / self.path.relative_to(self.root)
        self.feature = self.feature.rename(parent / self.feature.name)
        self.prepare_cleanup(empty=True)
        self.finish_archives()
        git(parent, "init", "-b", "nested")
        git(parent, "-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "-m", "nested")
        self.assertNotEqual(git(parent, "rev-parse", "HEAD"), self.context["version"])

    def hide_commit_object(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup(empty=True)
        self.finish_archives()
        head = self.context["version"]
        obj = self.root / ".git/objects" / head[:2] / head[2:]
        obj.rename(self.root / "hidden-commit")
        self.assertEqual(git(self.root, "rev-parse", "--verify", "HEAD"), head)
        with self.assertRaises(ValueError):
            git(self.root, "rev-parse", "--verify", "HEAD^{commit}")

    def test_intermediate_repository_blocks_cleanup(self):
        self.replace_source_repository()
        with self.assertRaises(ValueError):
            self.cleanup()

    def test_intermediate_repository_blocks_completion(self):
        self.replace_source_repository()
        self.complete(fail=True)

    def test_missing_commit_blocks_cleanup(self):
        self.hide_commit_object()
        with self.assertRaises(ValueError):
            self.cleanup()

    def test_missing_commit_blocks_completion(self):
        self.hide_commit_object()
        self.complete(fail=True)

    def test_removed_git_cannot_downgrade_preflight(self):
        self.prepare_cleanup(empty=True)
        (self.root / ".git").rename(self.root / "hidden-git")
        self.archive("--apply", fail=True)

    def check_removed_git(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup(empty=True)
        self.finish_archives()
        git(self.root, "-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "-m", "drift")
        (self.root / ".git").rename(self.root / "hidden-git")

    def test_removed_git_blocks_completion(self):
        self.check_removed_git()
        self.complete(fail=True)

    def test_removed_git_blocks_cleanup(self):
        self.check_removed_git()
        with self.assertRaisesRegex(ValueError, "Git"):
            self.cleanup()

    def drift_nested_workspace(self):
        from scripts.lib.recovery.baseline import git

        repo = self.root
        self.root = repo / "sub"
        self.root.mkdir()
        self.path = self.root / self.path.relative_to(repo)
        self.feature = self.feature.rename(self.root / self.feature.name)
        self.target = self.root / "archive" / self.feature.name
        git(repo, "init", "-b", "delivery")
        commit = ("-c", "user.name=test", "-c", "user.email=test@example.org",
                  "commit", "--allow-empty", "-m", "sample")
        (repo / ".git/info/exclude").write_text("/sub/")
        git(repo, *commit)
        self.context["version"] = git(repo, "rev-parse", "HEAD")
        self.write(self.path, dict(self.evidence, version=self.context["version"]))
        self.resources = ["[]"]
        self.sources = self.checklist()
        self.finish_archives()
        self.assertEqual(self.cleanup()["state"], "cleaned")
        git(repo, *commit)

    def test_nested_workspace_blocks_completion_after_drift(self):
        self.drift_nested_workspace()
        self.complete(fail=True)

    def test_nested_workspace_blocks_cleanup_after_drift(self):
        self.drift_nested_workspace()
        with self.assertRaisesRegex(ValueError, "交付版本"):
            self.cleanup()

    def test_empty_cleanup_rechecks_git_head(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup(empty=True)
        self.finish_archives()
        self.cleanup()
        git(self.root, "-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "-m", "drift")
        self.complete(fail=True)
        with self.assertRaisesRegex(ValueError, "交付版本"):
            self.cleanup()

    def test_recheck_does_not_override_rejected_or_unverified_delivery(self):
        self.prepare_cleanup(empty=True)
        self.finish_archives()
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(dict(self.context, verified=False))):
            self.complete(fail=True)
            with self.assertRaises(ValueError):
                self.cleanup()
        self.delivery("declined", "stop")
        with self.assertRaisesRegex(ValueError, "拒绝"):
            self.cleanup()
        self.complete(fail=True)

    def test_recheck_cannot_replace_a_missing_resource_action(self):
        from scripts.lib.workspace import locked

        self.prepare_cleanup()
        self.finish_archives()
        with locked(self.target), self.assertRaises(ValueError):
            self.cleanup()
        self.delivery("progress", ["清理复核", "6"])
        self.complete(fail=True)
        self.assertTrue(self.tree.exists())

    def test_cleanup_empty_approved_scope(self):
        self.resources = ["[]"]
        self.sources = self.checklist()
        self.finish_archives()
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertFalse(any(src.exists() for src in self.sources))
        self.assertTrue(self.complete()["written"])

    def test_cleanup_keeps_hidden_tracked_edits(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        self.finish_archives()
        git(self.tree, "update-index", "--assume-unchanged", "policy")
        policy = self.tree / "policy"
        policy.write_text("unique edit")
        with self.assertRaisesRegex(ValueError, "索引"):
            self.cleanup()
        self.assertTrue(self.writer.exists())
        self.assertEqual(policy.read_text(), "unique edit")

    def test_cleanup_rejects_same_name_replacement(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        self.finish_archives()
        self.writer.unlink()
        git(self.root, "worktree", "remove", str(self.tree))
        git(self.root, "worktree", "add", str(self.tree), "worker")
        self.writer.write_text("null")
        with self.assertRaisesRegex(ValueError, "归属|释放标记"):
            self.cleanup()
        self.assertTrue(self.writer.exists())

    def test_cleanup_late_ignored_file(self):
        self.prepare_cleanup()
        self.finish_archives()
        popen = subprocess.Popen
        inserted = []

        def race(command, *args, **kwargs):
            if not inserted and ("remove" in command or "move" in command) and "worktree" in command:
                (self.tree / "external").write_text("late user material")
                inserted.append(True)
            return popen(command, *args, **kwargs)

        with patch("subprocess.Popen", race), self.assertRaises(ValueError):
            self.cleanup()
        self.assertTrue(inserted)
        self.assertEqual([p.read_text() for p in self.tree.parent.rglob("external")],
                         ["late user material"])
        self.assertTrue((self.root / ".git/refs/heads/worker").exists())

    def test_cleanup_late_branch_recreation(self):
        from scripts.lib.recovery.baseline import git
        from scripts.lib.workspace import snapshot

        self.prepare_cleanup()
        self.finish_archives()
        popen = subprocess.Popen
        replacement = []
        ref = self.root / ".git/refs/heads/worker"

        def race(command, *args, **kwargs):
            if not replacement and ("update-ref" in command or "-d" in command):
                replacement.append(None)
                git(self.root, "branch", "-d", "worker")
                git(self.root, "branch", "worker")
                replacement[0] = snapshot(ref)
            return popen(command, *args, **kwargs)

        with patch("subprocess.Popen", race), self.assertRaises(ValueError):
            self.cleanup()
        self.assertEqual(replacement, [snapshot(ref)])
        self.assertIsNotNone(replacement[0])

    def test_cleanup_recovers_writer_receipt_failure(self):
        from scripts.lib.evidence_core import stage

        self.prepare_cleanup()
        self.finish_archives()
        with patch.object(stage, "process", side_effect=self.fail_writer_receipt(stage.process)):
            with self.assertRaisesRegex(OSError, "receipt"):
                self.cleanup()
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertFalse(self.tree.exists())

    @staticmethod
    def fail_writer_receipt(process):
        def append(args, folder, **kwargs):
            if kwargs.get("data", {}).get("basis", [None])[0] == "writer":
                raise OSError("receipt failed")
            return process(args, folder, **kwargs)
        return append

    def test_cleanup_records_archive_lock_failure(self):
        from scripts.lib.evidence_core.stage import read_records
        from scripts.lib.workspace import locked

        self.prepare_cleanup()
        self.finish_archives()
        with locked(self.target), self.assertRaisesRegex(ValueError, "正在写入"):
            self.cleanup()
        records, gap = read_records(self.pending.parent)
        self.assertFalse(gap)
        self.assertEqual(records[-1]["result"], "failed")
        self.assertIn("已归档待清理", records[-1]["body"])
        self.assertTrue(self.writer.exists())

    def test_cleanup_preserves_new_files_even_after_isolation(self):
        from scripts.lib.archive import move_exclusive

        self.prepare_cleanup()
        self.finish_archives()
        inserted = []

        def add_material(source, target):
            if source.name == "policy":
                late = source.parent / "external"
                late.write_text("ignored after verification")
                inserted.append(late)
            move_exclusive(source, target)

        with patch("scripts.lib.cleanup.move_exclusive", add_material), self.assertRaises(ValueError):
            self.cleanup()
        self.assertEqual([p.read_text() for p in inserted], ["ignored after verification"])
        self.assertTrue((self.root / ".git/refs/heads/worker").exists())

    def test_cleanup_rechecks_checkout_in_prepared_transaction(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        self.finish_archives()
        popen = subprocess.Popen
        new = self.tree.parent / "late"

        def race(command, *args, **kwargs):
            if "update-ref" in command and not new.exists():
                git(self.root, "worktree", "add", str(new), "worker")
            return popen(command, *args, **kwargs)

        with patch("subprocess.Popen", race), self.assertRaisesRegex(ValueError, "检出"):
            self.cleanup()
        self.assertEqual(git(new, "rev-parse", "HEAD"), self.context["version"])
        self.assertFalse((self.root / ".git/refs/heads/worker.lock").exists())

    def test_cleanup_blocks_switch_at_commit(self):
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        self.finish_archives()
        other = self.tree.parent / "other"
        git(self.root, "worktree", "add", str(other), "other")
        communicate = subprocess.Popen.communicate
        attempts = []

        def switch(proc, data=None, **kwargs):
            if data == b"commit\n" and "update-ref" in proc.args:
                attempts.append(subprocess.run(["git", "-C", other, "switch", "worker"],
                                               capture_output=True))
            return communicate(proc, data, **kwargs)

        with patch.object(subprocess.Popen, "communicate", switch):
            self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertEqual(len(attempts), 1)
        self.assertNotEqual(attempts[0].returncode, 0)
        self.assertEqual(git(other, "symbolic-ref", "HEAD"), "refs/heads/other")
        self.assertEqual(git(other, "rev-parse", "HEAD"), self.context["version"])
        self.assertFalse(list((self.root / ".git").rglob("HEAD.lock")))

    def test_cleanup_retains_open_writer(self):
        self.prepare_cleanup()
        self.finish_archives()
        policy = self.tree / "policy"
        with policy.open("ab") as pending:
            with self.assertRaisesRegex(ValueError, "写句柄"):
                self.cleanup()
            pending.write(b"late material")
        self.assertEqual(policy.read_bytes(), b"originallate material")
        self.assertTrue(self.writer.exists())

    def test_cleanup_locates_interrupted_move(self):
        from pathlib import Path
        from scripts.lib.recovery.baseline import git

        self.prepare_cleanup()
        self.finish_archives()
        run = subprocess.run
        moved = []

        def interrupt(command, *args, **kwargs):
            result = run(command, *args, **kwargs)
            if "worktree" in command and "move" in command:
                moved.append(Path(command[-1]))
                raise KeyboardInterrupt
            return result

        with patch("subprocess.run", interrupt), self.assertRaises(KeyboardInterrupt):
            self.cleanup()
        with self.assertRaises(ValueError) as stopped:
            self.cleanup()
        self.assertIn(str(moved[0]), str(stopped.exception))
        self.assertIn("人工", str(stopped.exception))
        self.assertEqual((moved[0] / "policy").read_text(), "original")
        self.assertEqual(git(moved[0], "branch", "--show-current"), "worker")
        self.assertFalse(self.tree.exists())

    def test_missing_push_blocks_first_archive(self):
        sources = self.checklist(before=["merge"])
        self.archive("--apply", fail=True)
        self.assertTrue(all(source.is_dir() for source in sources))

    def test_second_pending_cannot_replace_approved_actions(self):
        self.checklist(before=[], receipt_kind="pending")
        self.archive("--apply", fail=True)

    def test_second_pending_is_invalid_even_after_all_prior_actions(self):
        self.checklist(before=["merge", "push"], receipt_kind="pending")
        self.archive("--apply", fail=True)

    def test_repeated_merge_cannot_replace_push(self):
        self.checklist(before=["merge", "merge"])
        self.archive("--apply", fail=True)

    def test_preflight_cannot_count_as_all_prior_progress(self):
        self.checklist(before=[])
        self.archive("--apply", fail=True)

    def test_already_archived_batch_still_requires_prior_push(self):
        self.resources = ["[]"]
        sources = self.checklist(before=["merge"])
        # Reconstruct the interrupted state left by the old coordinator.
        self.target.parent.mkdir()
        for source in sources:
            target = self.target.parent / source.name
            source.rename(target)
            self.delivery("progress", str(target))
        self.complete(fail=True)
        with self.assertRaisesRegex(ValueError, "逐项进度"):
            self.cleanup()

    def test_verified_prior_actions_allow_completion(self):
        self.resources = ["[]"]
        self.sources = self.checklist(before=["merge", "push"])
        self.finish_archives()
        self.assertEqual(self.cleanup()["state"], "cleaned")
        self.assertTrue(self.complete()["written"])

    def test_cross_references_use_verified_progress(self):
        sources = self.checklist(before=["merge", "push"])
        original = (sources[1] / "b.md").read_bytes()
        self.archive("--apply")
        self.feature = sources[1]
        self.archive("--apply", fail=True)
        self.delivery("progress", str(self.target))
        self.archive("--apply")
        self.assertEqual((self.target.parent / "spec-2/b.md").read_bytes(), original)

    def test_external_drift_blocks_first_move_and_resume(self):
        sources = self.checklist()
        external = self.root / "external"
        hidden = external.rename(self.root / "hidden")
        self.archive("--apply", fail=True)
        hidden.rename(external)
        self.archive("--apply")
        self.delivery("progress", str(self.target))
        self.feature = sources[1]
        external.rename(hidden)
        self.archive("--apply", fail=True)
        external.write_bytes(b"outside")
        self.archive("--apply", fail=True)

    def test_archived_external_reference_still_guards_next_move(self):
        sources = self.checklist()
        for self.feature in sources[:2]:
            self.delivery("progress", self.archive("--apply")["target"])
        self.feature = sources[2]
        external = self.root / "external"
        hidden = external.rename(self.root / "hidden")
        # A decoy at the new relative location must not satisfy the original link.
        (self.target.parent / "external").write_bytes(b"outside")
        self.archive("--apply", fail=True)
        external.write_bytes(b"outside")
        self.archive("--apply", fail=True)
        external.rename(self.root / "replacement")
        hidden.rename(external)
        self.archive("--apply")
        self.assertTrue(sources[3].is_dir())

    def test_other_receipted_task_cannot_impersonate_approval(self):
        sources = self.checklist()
        original = self.task
        del self.task
        from scripts.lib.archive import preflight_checklist
        rows = preflight_checklist([(src, self.target.parent / src.name, self.context) for src in sources])
        self.delivery("pending", json.dumps(rows))
        self.assertNotEqual(original, self.task)
        with patch.dict(os.environ, SDD_ARCHIVE_TASK=json.dumps(dict(self.scope, task=self.task))):
            self.archive("--apply", fail=True)
        self.task = original
        with TemporaryDirectory() as other:
            self.workspace = other
            self.archive("--apply", fail=True)
        self.workspace = self.root
        with patch.dict(os.environ):
            del os.environ["SDD_ARCHIVE_TASK"]
            self.archive("--apply", fail=True)
        altered = self.delivery("progress", json.dumps(rows[:-1]))
        with patch.dict(os.environ, SDD_ARCHIVE_TASK=json.dumps(dict(self.scope, sequence=altered["sequence"]))):
            self.archive("--apply", fail=True)
        self.archive("--apply", fail=True)

    def test_missing_changed_or_tampered_basis_blocks_move(self):
        sources = self.checklist()
        for change in (dict(sources=list(map(str, sources[:-1]))), dict(dependencies={}),
                       dict(task="missing-" + "0" * 32), dict(sequence=2)):
            with self.subTest(change=change), patch.dict(
                    os.environ, SDD_ARCHIVE_TASK=json.dumps(dict(self.scope, **change))):
                self.archive("--apply", fail=True)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(dict(self.context, archive_receipt=""))):
            self.archive("--apply", fail=True)
        self.pending.write_text(self.pending.read_text().replace("spec-4", "spec-5"))
        self.context["archive_receipt"] = hashlib.sha256(self.pending.read_bytes()).hexdigest()
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(self.context)
        self.archive("--apply", fail=True)
        self.assertTrue(all(src.is_dir() for src in sources))

    def test_unknown_move_or_reoccupied_source_stops_recovery(self):
        sources = self.checklist()
        self.archive("--apply")
        self.feature.mkdir()
        self.archive("--apply", fail=True)
        self.feature.rename(self.root / "unrelated")
        self.delivery("progress", str(self.target))
        self.feature = sources[1]
        (self.target / "a.md").write_text("changed")
        self.archive("--apply", fail=True)
        self.assertTrue(all(src.is_dir() for src in sources[1:]))

    def test_resume_only_unrecorded_step(self):
        from scripts.lib.ownership import locked

        sources = self.checklist()
        retained = self.root / "retained"
        retained.write_text("unique")
        for self.feature in sources[:2]:
            result = self.archive("--apply")
            self.delivery("progress", result["target"])
        self.feature = sources[2]
        before = self.snapshot()
        with locked(self.feature):
            self.archive("--apply", fail=True)
        self.assertEqual(before, self.snapshot())
        self.delivery("interrupted", "C locked")
        result = self.archive("--apply")
        after = self.snapshot()
        self.assertTrue(sources[3].exists())
        self.feature = sources[3]
        self.archive("--apply", fail=True)
        self.feature = sources[2]
        self.assertEqual(self.archive("--dry-run")["state"], "completed")
        self.assertEqual(self.archive("--apply"), result)
        self.assertEqual(after, self.snapshot())
        self.delivery("progress", result["target"])
        self.feature = sources[3]
        self.archive("--apply")
        self.assertEqual(retained.read_text(), "unique")
        self.assertTrue(all((self.target.parent / src.name).is_dir() for src in sources))

    def test_consensus_cannot_be_archived_with_an_explicit_root(self):
        self.root = self.root / "consensus"
        self.root.mkdir()
        self.feature = self.feature.rename(self.root / self.feature.name)
        self.archive("--dry-run", fail=True)
        self.archive("--apply", fail=True)

    def test_publication_required_only_for_whole_feature(self):
        from scripts.api import acceptance_errors

        local = self.context.copy()
        local.pop("published_issues", None)
        self.assertFalse(acceptance_errors(self.feature, "01", context=local, final=True))
        for changes in ({}, {"published_issues": ["01", "02"]}, {"published_issues": ["01", "01"]}):
            with self.subTest(changes=changes):
                context = dict(local, **changes)
                self.assertTrue(acceptance_errors(self.feature, context=context))
                with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
                    self.archive("--dry-run", fail=True)
                    self.archive("--apply", fail=True)
                    self.assertFalse(self.target.exists())

    def enable_timing(self):
        self.root = self.root / ".sdd"
        self.root.mkdir()
        self.feature = self.feature.rename(self.root / self.feature.name)
        self.target = self.root / "archive" / self.feature.name
        (self.root / "config.yaml").write_text("process_improvement: true")

    def test_closed_stderr_and_unavailable_timing_preserve_archive_result(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from scripts.lib.cli import main

        self.enable_timing()
        args = ["archive", str(self.feature), "--root", str(self.root), "--apply"]
        closed = io.StringIO()
        closed.close()
        with patch.dict(os.environ, SDD_TIMING_DB=str(self.root)), redirect_stderr(closed):
            with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT="{}"):
                for stream in (closed, None):
                    with redirect_stderr(stream), redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(main(args), 1)
                        self.assertFalse(json.loads(out.getvalue())["ok"])
                        self.assertTrue(self.feature.exists())
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args), 0)
                self.assertEqual(json.loads(out.getvalue())["state"], "archived")

    def test_nested_fence_does_not_hide_following_link(self):
        decision = self.feature / "decision.md"
        example = "- > ~~~md\n  > [r]: missing.md\n  > ~~~\n"
        decision.write_text(example)
        self.archive("--dry-run")
        decision.write_text(example + "[real](missing.md)\n")
        self.archive("--dry-run", fail=True)

    def test_preflight_requires_current_acceptance_and_is_read_only(self):
        self.assertEqual(self.archive()["state"], "completed")
        self.assertFalse(self.target.parent.exists())
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT="{}"):
            self.archive("--apply", fail=True)
        self.ticket("01", status="claimed")
        self.archive(fail=True)

    invoke = test_acceptance.Acceptance.invoke
    call = test_acceptance.Acceptance.call

    def test_dispatch_to_delivery_summary_survives_archive(self):
        import io
        from contextlib import redirect_stdout
        from scripts.api import resolve_feature
        from scripts.lib.cli import main

        self.enable_timing()
        consensus = self.root / "consensus" / "demo.md"
        consensus.parent.mkdir()
        consensus.write_bytes(b"shared")
        self.assertEqual(resolve_feature(self.root, root=self.root), self.feature)
        self.token = ""
        cache = TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        with patch.dict(os.environ, SDD_TIMING_DB=os.path.join(cache.name, "run.db"),
                        SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="dispatch"):
            self.token = self.call("acquire", self.feature, "--workspace", self.root.parent, "--run", "r")["token"]
            self.call("release", self.feature)
            with patch.dict(os.environ, SDD_TIMING_EVENT="precheck", SDD_ACCEPTANCE_CONTEXT="{}"):
                for _ in range(2):
                    self.archive("--apply", fail=True)
            with patch.dict(os.environ, SDD_TIMING_EVENT="verified"):
                self.archive("--apply")
            with redirect_stdout(io.StringIO()) as output:
                args = ["timing", "summary", str(self.target), "--full"]
                self.assertEqual(main(args, retro=True), 0)
            events = json.loads(output.getvalue())["events"]
        self.assertEqual([(e["stage"], e["result"]) for e in events], [
            ("dispatch", "ok"), ("dispatch", "ok"), ("delivery", "failed"), ("delivery", "ok")])
        self.assertEqual(consensus.read_bytes(), b"shared")
        with self.assertRaises(ValueError):
            resolve_feature(self.root, root=self.root)

    def test_dispatch_and_concurrent_writer_block_archive(self):
        from scripts.lib.ownership import locked
        self.token = ""
        self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]
        self.archive(fail=True)
        self.archive("--apply", fail=True)
        self.call("release", self.feature)
        with locked(self.feature):
            self.archive("--apply", fail=True)
        self.archive("--dry-run")

    def test_archive_preserves_materials_and_linked_followup(self):
        (self.feature / "execution.yaml").write_text("base: {format_version: 1}")
        (self.feature / "scratch").write_text("temporary")
        (self.feature / "decision.md").write_text("[spec](spec.md)")
        before = {self.target / p.relative_to(self.feature): v for p, v in self.snapshot().items()}
        self.archive()
        self.assertEqual(self.archive("--apply")["state"], "archived")
        self.assertFalse(self.feature.exists())
        self.assertEqual(before, self.snapshot())
        followup = self.root / "spec-fix"
        followup.mkdir()
        (followup / "spec.md").write_text(f"[history]({self.target}/spec.md)")
        self.feature = followup
        self.issues = followup / "issues"
        self.issues.mkdir()
        self.record("01")
        self.archive("--apply")
        self.assertTrue(before.items() <= self.snapshot().items())

    def test_archive_refuses_unversioned_recovery_records(self):
        (self.feature / "execution.yaml").write_text("base: abc")
        self.archive("--apply", fail=True)
        self.assertFalse(self.target.exists())

    def test_existing_empty_target_is_never_replaced(self):
        self.archive()
        self.target.mkdir(parents=True)
        original = self.target.stat().st_ino
        self.archive("--apply", fail=True)
        self.archive(fail=True)
        self.assertEqual(original, self.target.stat().st_ino)

    def test_relocated_reference_preserves_bytes(self):
        (self.root / "ref.md").write_text("# Notes")
        original = b"[link][r]\r\n\r\n[r]: ../ref.md\r\n"
        (self.feature / "decision.md").write_bytes(original)
        self.archive("--dry-run")
        self.archive("--apply")
        self.assertEqual((self.target / "decision.md").read_bytes(), original)

    def test_link_after_list_fence_is_real(self):
        (self.feature / "decision.md").write_text(
            "100. ~~~md\n     示例\n     ~~~\n\n     [真实引用](../ref.md)\n")
        self.archive("--dry-run", fail=True)
        self.archive("--apply", fail=True)

    def test_indented_paragraph_link_blocks_archive(self):
        (self.feature / "decision.md").write_text("正文\n    [real](../ref.md)")
        for flags in ((), ("--apply",)):
            with self.subTest(flags=flags):
                self.archive(*flags, fail=True)

    def test_continuous_paragraph_links_at_same_quote_depth_block_archive(self):
        for prefix in ("", "> ", "> > "):
            text = f"{prefix}正文\n{prefix}续行\n{prefix}    [real](../ref.md)"
            (self.feature / "decision.md").write_text(text)
            for flags in ((), ("--apply",)):
                with self.subTest(prefix=prefix, flags=flags):
                    self.archive(*flags, fail=True)

    def test_literal_backticks_leave_links_visible(self):
        for text in (
            r"\`[real](../ref.md)\`",
            r"\\\`[real](../ref.md)\`",
            r"\``[real](../ref.md)``",
            "``[real](../ref.md)`",
        ):
            (self.feature / "decision.md").write_text(text)
            for flags in ((), ("--apply",)):
                with self.subTest(text=text, flags=flags):
                    self.archive(*flags, fail=True)

    def test_code_examples_survive_archive(self):
        examples = (
            "正文\n>     [demo](../ref.md)\n",
            "> 正文\n    [demo](../ref.md)\n",
            "> 正文\n> >     [demo](../ref.md)\n",
            "> > 正文\n>     [demo](../ref.md)\n",
            "正文\n>     示例\n    [demo](../ref.md)\n",
            r"\\`[demo](../ref.md)`" + "\n",
            r"\``[demo](../ref.md)\`" + "\n",
            "``a ` [demo](../ref.md) ` b``\n",
            "    [r]: ../ref.md\n",
            "> ```md\n> [r]: ../ref.md\n> ```\n",
            "> ```[demo](../ref.md)```\n",
            "Text `[demo](../ref.md)`\n",
        )
        decision = self.feature / "decision.md"
        for example in examples:
            with self.subTest(example=example):
                decision.write_text(example)
                self.archive()
        decision.write_text("\n".join(examples))
        self.archive("--apply")
        self.assertEqual((self.target / decision.name).read_text(), "\n".join(examples))

    def test_container_definitions_cannot_bypass_archive_checks(self):
        for flags in ((), ("--apply",)):
            for definition in (
                "> [r]: ../ref.md",
                "> - ```md\n>   example\n> [r]: ../ref.md",
                "> ```md\n> example\n[r]: ../ref.md",
                "```example```\n\n[r]: ../ref.md",
                "> `example` [real](../ref.md)",
                "- [r]: ../ref.md",
                "1) > - [r]:\n   >   <../ref.md>",
                "- item\n\n      [r]: ../ref.md",
                "> [long\n> label]:\n> ../ref.md",
                "> [r]:\n> <unterminated",
            ):
                with self.subTest(flags=flags, definition=definition):
                    label = "long label" if "long" in definition else "r"
                    (self.feature / "decision.md").write_text(f"[link][{label}]\n\n{definition}\n")
                    self.archive(*flags, fail=True)

    def test_reference_anchors_survive_move_and_examples_are_ignored(self):
        (self.feature / "ref.md").write_text("# Notes")
        docs = self.feature / "docs"
        docs.mkdir()
        (docs / "decision.md").write_text(
            '# Local\n[link][r] [here][] [web]\n\n'
            '[r]: <../ref.md#notes> "Notes"\n[here]: #local\n[web]: https://example.org\n\n'
            '```md\n[demo][r]\n\n[r]: ../../missing.md\n```\n'
        )
        self.archive()
        self.archive("--apply")

    def test_only_originally_missing_references_block_move(self):
        decision = self.feature / "decision.md"
        decision.write_text("[log](evidence/missing.txt)")
        self.archive(fail=True)
        self.archive("--apply", fail=True)
        (self.root / "log").write_text("baseline")
        decision.write_text("[log](../log)")
        self.archive("--apply")

    def test_concurrent_archive_rechecks_final_evidence(self):
        from scripts.api import requirements_digest
        self.record("02")
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(self.context)
        self.archive("--apply", fail=True)
        proof = self.feature / "evidence/log"
        proof.parent.mkdir()
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        self.write(proof.parent / "acceptance.md", dict(
            self.evidence, requirements=requirements_digest(self.feature),
            results=["01 integrated", "02 integrated"], references={"evidence/log": digest}))
        proof.write_text("abc")
        self.archive()
        proof.write_text("changed")
        self.archive("--apply", fail=True)
        proof.write_text("abc")
        self.token = ""
        self.call("archive", self.feature, "--root", self.root, "--apply", race=True)
        self.assertEqual((self.target / "evidence/log").read_text(), "abc")
        self.call("acquire", self.target, "--workspace", self.root, "--run", "r", fail=True)
