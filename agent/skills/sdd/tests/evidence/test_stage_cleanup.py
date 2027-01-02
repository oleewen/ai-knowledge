import subprocess
from pathlib import Path

from support.stage_support import ArchiveFixture, DATA, EvidenceCase
from scripts.api import current_context


DONE = dict(DATA, stage="delivery", result="completed")


class CleanupFixture(EvidenceCase):
    def append(self, task=None, data=DONE):
        target = ("--task", task) if task else ("--new", "demo")
        return self.call("evidence-append", *target, data=data)

    def clean(self, records, expected=0):
        return self.call("evidence-cleanup", "--task", records[0]["task"],
                         data=None, expected=expected)

    def inject(self, records, hook, *, crash=False, data=None):
        import json
        script = """
import os, runpy, sys
from pathlib import Path
target = Path(sys.argv.pop(1))
sys.argv.pop(0)
def audit(event, args):
""" + hook + """
sys.addaudithook(audit)
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        output = self.run_cli("evidence-append" if data else "evidence-cleanup",
                              "--task", records[0]["task"], "--workspace", self.root,
                              python_args=("-c", script, records[-1]["path"]),
                              data=json.dumps(data), expected=77 if crash else 1)
        if not crash:
            return json.loads(output)


class Cleanup(CleanupFixture):
    def test_consensus_subtree_cannot_be_a_cleanup_workspace(self):
        project = self.root
        self.root = project / "sample"
        self.root.mkdir()
        record = self.append()
        relative = Path(record["path"]).relative_to(self.root)
        protected = project / ".sdd/consensus/sample"
        protected.parent.mkdir(parents=True)
        self.root = self.root.rename(protected)
        before = (protected / relative).read_bytes()
        result = self.clean([record], expected=1)
        self.assertIn("共识", result["errors"][0]["message"])
        self.assertEqual((protected / relative).read_bytes(), before)

    def test_clean_exemption_is_per_untracked_record(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=t@example.org",
                            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                            *args], cwd=self.root, check=True)

        git("init", "-q")
        git("commit", "-qm", "start", "--allow-empty")
        paths = [Path(self.call("evidence-append", "--new", "demo", data=DONE)["path"])
                 for _ in range(2)]
        for feature in (self.root / "spec-a", self.root / ".sdd/spec-a"):
            def dirty():
                return current_context(feature, {"commands": "test"})["dirty"]

            self.assertEqual(dirty(), "clean")
            unknown = paths[0].with_name("notes")
            unknown.write_text("keep")
            self.assertNotEqual(dirty(), "clean")
            unknown.unlink()
        saved = paths[0].read_bytes()
        paths[0].write_bytes(saved + b"fake")
        self.assertNotEqual(dirty(), "clean")

    def test_simple_delivery_only_removes_own_records(self):
        other = Path(self.append()["path"])
        original = other.read_bytes()
        start = self.append(data=DATA)
        self.clean([start], expected=1)
        self.assertTrue(Path(start["path"]).exists())
        done = self.append(start["task"])
        self.assertEqual(self.clean([start, done])["remaining"], [])
        self.assertFalse(Path(done["path"]).parent.exists())
        self.assertEqual(other.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.root / ".sdd"])
        self.assertEqual(list((self.root / ".sdd").iterdir()), [other.parent.parent])

    def test_impact_handoff_preserves_unfinished_delivery(self):
        current = {"stage": "impact", "version": "abc", "dependencies": {"base": "123"}}
        for result in ("declined", "failed", "interrupted", "completed"):
            with self.subTest(result=result):
                impact = self.append(data=dict(current, result="passed", basis=["tests passed"],
                                               body="No outstanding risks"))
                task = impact["task"]
                read = ("evidence-read", "--task", task)
                self.assertEqual(self.call(*read, data=None)["records"][0]["stage"], "impact")
                self.assertEqual(self.call(*read, "--current", data=current)["latest"]["result"], "passed")
                self.append(task, dict(current, stage="delivery", result=result,
                                       basis=["checklist"], body=result))
                history = self.call(*read, data=None)["records"]
                self.assertEqual([(r["stage"], r["result"]) for r in history],
                                 [("impact", "passed"), ("delivery", result)])
                if result == "completed":
                    self.assertEqual(self.clean([impact])["remaining"], [])
                else:
                    self.clean([impact], expected=1)
                    self.assertEqual(self.call(*read, data=None)["records"], history)

    def test_crash_in_isolation(self):
        done = self.append()
        self.inject([done], """
    if event == "os.remove" and args[0] == target.name:
        os._exit(77)
""", crash=True)
        folder = Path(done["path"]).parent
        isolated, = folder.glob(".cleanup-*/*.md")
        original = isolated.read_bytes()
        foreign = isolated.rename(folder / "saved")
        isolated.write_text("keep")
        self.clean([done], expected=1)
        self.assertEqual(isolated.read_text(), "keep")
        isolated.rename(self.root / "notes")
        foreign.rename(isolated)
        self.assertEqual(isolated.read_bytes(), original)
        self.clean([done])
        self.assertFalse(isolated.exists())
        self.assertFalse(folder.exists())

    def test_missing_committed_failure_is_not_a_pending_append(self):
        done = self.append()
        task = done["task"]
        failed = self.append(task, dict(DONE, result="failed"))
        Path(failed["path"]).rename(self.root / "missing")
        self.call("evidence-read", "--task", task, expected=1)
        self.call("evidence-append", "--task", task, data=DONE, expected=1)
        self.clean([done], expected=1)

    def test_crash_before_publish(self):
        done = self.append(data=dict(DONE, result="pending"))
        failed = dict(DONE, result="failed")
        self.inject([done], """
    if event == "os.rename" and args[1] == "00000002.md":
        os._exit(77)
""", crash=True, data=failed)
        current = {k: DONE[k] for k in ("version", "stage", "dependencies")}
        args = ("evidence-read", "--task", done["task"], "--current")
        read = self.call(*args, data=current)
        self.assertIsNone(read["latest"])
        self.assertTrue(read["incomplete"])
        self.call("evidence-append", "--task", done["task"], data=DATA, expected=1)
        self.clean([done], expected=1)
        self.assertEqual(self.append(done["task"], failed)["sequence"], 2)
        self.assertEqual(self.call(*args, data=current)["latest"]["result"], "failed")
        self.clean([done], expected=1)

        self.call("evidence-append", "--task", done["task"], data=DONE, expected=1)
        self.append(done["task"], dict(DONE, result="progress"))
        self.append(done["task"])
        self.clean([done])
        self.assertEqual(list(Path(done["path"]).parent.parent.iterdir()), [])

    def test_crash_after_publish_before_commit(self):
        for result in ("failed", "completed"):
            with self.subTest(result=result):
                first = self.append(data=DATA if result == "completed" else dict(DONE, result="pending"))
                self.inject([first], """
    pass
sys.path.insert(0, str(Path(sys.argv[0]).resolve().parents[1]))
from scripts.lib.evidence_core import store as stage_store
attribute = stage_store.attribute
def interrupt(fd, task, value=None):
    if value and len(value) % 32 == 0 and (target.parent / "00000002.md").exists():
        os._exit(77)
    return attribute(fd, task, value)
stage_store.attribute = interrupt
""", crash=True, data=dict(DONE, result=result))
                task = first["task"]
                path = Path(first["path"]).with_name("00000002.md")
                self.assertEqual(path.stat().st_nlink, 1)
                current = {k: DONE[k] for k in ("version", "stage", "dependencies")}
                read = self.call("evidence-read", "--task", task, "--current", data=current)
                self.assertEqual(read["latest"]["result"], result)
                self.assertEqual(len(read["records"]), 2)
                if result == "failed":
                    self.clean([first], expected=1)
                    self.append(task, dict(DONE, result="progress"))
                    self.assertEqual(self.append(task)["sequence"], 4)
                self.clean([first])
                self.assertFalse(path.parent.exists())

    def test_publish_exit_immediately_after_rename(self):
        first = self.append(data=DATA)
        self.inject([first], """
    pass
sys.path.insert(0, str(Path(sys.argv[0]).resolve().parents[1]))
from scripts.lib.evidence_core import store as stage_store
move = stage_store.move_exclusive
def interrupt(*args, **kwargs):
    move(*args, **kwargs)
    os._exit(77)
stage_store.move_exclusive = interrupt
""", crash=True, data=DONE)
        task = first["task"]
        records = self.call("evidence-read", "--task", task)["records"]
        self.assertEqual([r["sequence"] for r in records], [1, 2])
        self.clean([first])
        self.assertFalse(Path(first["path"]).parent.exists())

    def test_replaced_publish_source_is_preserved(self):
        first = self.append(data=DATA)
        self.inject([first], """
    if event == "os.rename" and args[1] == "00000002.md":
        replacement = target.parent.parent / "other"
        replacement.write_text("keep")
        os.replace(replacement, args[0], dst_dir_fd=args[2])
""", data=DONE)
        folder = Path(first["path"]).parent
        self.assertFalse((folder / "00000002.md").exists())
        saved, = (p for p in folder.parent.iterdir() if p.is_file())
        self.assertEqual(saved.read_text(), "keep")

    def test_isolated_swap(self):
        done = self.append()
        self.inject([done], """
    if event == "os.remove" and args[0] == target.name:
        import os
        replacement = target.parent / "replacement"
        replacement.write_text("keep")
        os.replace(replacement, target.name, dst_dir_fd=args[1])
""")
        self.assertEqual(Path(done["path"]).read_text(), "keep")

    def test_replace_between_check_and_removal(self):
        done = self.append()
        self.inject([done], """
    if event in ("os.rename", "os.remove") and args[0] == target.name and target.exists():
        target.write_text("keep me")
""")
        self.assertEqual(Path(done["path"]).read_text(), "keep me")

    def test_partial_failure_retries_only_remaining(self):
        other = Path(self.append()["path"])
        before = other.read_bytes()
        first = self.append(data=DATA)
        done = self.append(first["task"])
        records = [first, done]
        result = self.inject(records, """
    if event == "os.remove" and args[0] == target.name:
        raise PermissionError("injected")
""")
        self.assertEqual(result["remaining"], [done["path"]])
        self.assertFalse(Path(first["path"]).exists())
        self.assertTrue(Path(done["path"]).exists())
        self.clean(records)
        self.assertFalse(Path(done["path"]).exists())
        self.assertEqual(other.read_bytes(), before)

    def test_forgery_and_symlink(self):
        done = self.append()
        path = Path(done["path"])
        other = self.append()
        sentinel = Path(other["path"])
        before = sentinel.read_bytes()
        path.write_bytes(before.replace(other["task"].encode(), done["task"].encode()) + b"fake")
        self.clean([done], expected=1)
        self.call("evidence-read", "--task", done["task"], expected=1)
        self.assertTrue(path.read_bytes().endswith(b"fake"))
        path.unlink()
        path.symlink_to(sentinel)
        self.clean([done], expected=1)
        self.assertTrue(path.is_symlink())
        self.assertEqual(sentinel.read_bytes(), before)

    def test_unknown_sibling_is_preserved(self):
        done = self.append()
        record = Path(done["path"])
        unknown = record.with_name("notes")
        unknown.write_text("user")
        self.assertEqual(self.clean([done])["preserved"], [str(unknown)])
        self.assertFalse(record.exists())
        self.assertEqual(unknown.read_text(), "user")

    def test_retry_directory_failure(self):
        done = self.append()
        result = self.inject([done], """
    if event == "os.rmdir" and args[0] == target.parent.name:
        raise PermissionError("injected")
""")
        self.assertTrue(result["delivered"])
        self.assertEqual(result["remaining"], [str(Path(done["path"]).parent)])
        self.clean([done])
        self.assertFalse(Path(done["path"]).parent.exists())

    def test_recreated_task_directory_has_no_authority(self):
        done = self.append()
        path = Path(done["path"])
        old = path.parent.rename(self.root / "old")
        path.parent.mkdir()
        (old / path.name).rename(path)
        self.clean([done], expected=1)
        self.assertTrue(path.exists())


class ArchivedCleanup(ArchiveFixture, CleanupFixture):
    def test_archive_preserves_formal_reference(self):
        import hashlib
        formal = self.feature / "evidence/report.txt"
        formal.parent.mkdir()
        formal.write_bytes(b"passed")
        refs = {"evidence/report.txt": hashlib.sha256(b"passed").hexdigest()}
        self.write(self.path, dict(self.evidence, references=refs))
        originals = {p.relative_to(self.feature): p.read_bytes()
                     for p in self.feature.rglob("*") if p.is_file()}
        start = self.append(data=dict(DONE, result="pending", basis=[str(self.target)]))
        self.assertEqual(self.archive("--dry-run")["state"], "completed")
        self.assertFalse(self.target.exists())
        self.assertEqual(self.archive("--apply")["state"], "archived")
        self.append(start["task"], dict(DONE, result="progress", basis=[str(self.target)]))
        done = self.append(start["task"])
        self.clean([start, done])
        self.assertEqual(originals, {p.relative_to(self.target): p.read_bytes()
                                    for p in self.target.rglob("*") if p.is_file()})
        self.assertFalse(Path(done["path"]).parent.exists())
