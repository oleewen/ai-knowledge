from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
from unittest import TestCase
from unittest.mock import patch

from modules.core.foundation.common import git
from modules.core.foundation.common.git import inspect


def fixture_git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.check_output(["git", *args], cwd=root, env=env)


class IsolatedGitTestCase(TestCase):
    def setUp(self):
        # Queries strip GIT_* variables, so isolate both processes via HOME and XDG.
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        environment = patch.dict(os.environ, HOME=home.name, XDG_CONFIG_HOME=home.name)
        environment.start()
        self.addCleanup(environment.stop)


class GitTests(IsolatedGitTestCase):
    def test_temp_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(subprocess.CalledProcessError):
                inspect(tmp)
            fixture_git(tmp, "init", "-q")
            fixture_git(tmp, "remote", "add", "other", "local/path")
            (Path(tmp) / "a b").touch()
            status = inspect(tmp)
            self.assertIsNone(status["commit"])
            self.assertEqual(status["remote"], "local/path")
            self.assertIn(b"?? a b", status["status"])
            self.assertFalse((Path(tmp) / ".git/index").exists())


class QueryTests(IsolatedGitTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "repo"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.org")
        self.git("config", "user.name", "Test")

    def git(self, *args):
        return fixture_git(self.root, *args)

    def commit(self):
        self.git("commit", "-qm", "fixture", "--allow-empty")
        return self.git("rev-parse", "HEAD").strip().decode()

    def test_create_branch_checks_current_identity(self):
        head = self.commit()
        result = git.create_branch(self.root, "topic", branch="main", expected=head)
        self.assertEqual(result.before, result.after)
        self.assertEqual(result.after, ("main", head))
        self.assertEqual(git.resolve_commit(self.root, "topic"), head)
        self.commit()
        with self.assertRaises(ValueError):
            git.create_branch(self.root, "late", branch="main", expected=head)
        self.assertIsNone(git.resolve_commit(self.root, "late"))

    def test_switch_guards_target_and_dirty_tree(self):
        old = self.commit()
        self.git("branch", "topic")
        head = self.commit()
        args = dict(branch="main", expected=head, target_head=old)
        with self.assertRaises(ValueError):
            git.switch_branch(self.root, "topic", **dict(args, target_head=head))
        result = git.switch_branch(self.root, "topic", **args)
        self.assertEqual(result.after, ("topic", old))
        (self.root / "local").touch()
        with self.assertRaises(ValueError):
            git.switch_branch(self.root, "main", branch="topic", expected=old, target_head=head)
        self.assertEqual(git.current_branch(self.root), "topic")

    def test_linked_tree_occupancy_and_removal(self):
        head = self.commit()
        self.git("branch", "topic")
        path = self.root.parent / "linked"
        args = dict(branch="main", expected=head, target_head=head)
        created = git.add_worktree(self.root, path, "topic", **args)
        self.assertEqual(created.after, ("topic", head))
        with self.assertRaises(subprocess.CalledProcessError):
            git.switch_branch(self.root, "topic", **args)
        self.assertEqual(git.current_branch(self.root), "main")
        removed = git.remove_worktree(self.root, path, "topic", **args)
        self.assertEqual(removed.before, created.after)
        self.assertFalse(path.exists())
        self.assertEqual(git.resolve_commit(self.root, "topic"), head)

    def test_fast_forward_only_pins_source(self):
        old = self.commit()
        self.git("branch", "topic")
        head = self.commit()
        args = dict(branch="main", expected=head, source_head=old)
        with self.assertRaises(ValueError):
            git.fast_forward(self.root, "topic", **args)
        self.git("switch", "-q", "topic")
        result = git.fast_forward(self.root, "main", branch="topic", expected=old,
                                  source_head=head)
        self.assertEqual(result.after, ("topic", head))

    def test_isolated_merge_preserves_conflict(self):
        self.commit()
        path = self.root.parent / "linked"
        self.git("worktree", "add", "-q", "-b", "topic", path)
        for root in (self.root, path):
            (root / "file").write_text(root.name)
            fixture_git(root, "add", "file")
            fixture_git(root, "commit", "-qm", "change")
        head = git.resolve_commit(self.root)
        topic = git.resolve_commit(path)
        with self.assertRaises(ValueError):
            git.merge_isolated(self.root, "topic", branch="main", expected=head,
                               source_head=topic)
        with self.assertRaises(subprocess.CalledProcessError) as error:
            git.merge_isolated(path, "main", branch="topic", expected=topic,
                               source_head=head)
        self.assertIn(b"CONFLICT", error.exception.output)
        self.assertIn(b"AA file", git.status(path))
        self.assertEqual(git.resolve_commit(path, "MERGE_HEAD"), head)
        self.assertEqual(git.status(self.root), b"")

    def test_interrupted_write_reports_observed_head_without_retry(self):
        head = self.commit()
        self.git("branch", "topic")
        real_run = subprocess.run
        writes = []

        def interrupt(argv, **kwargs):
            result = real_run(argv, **kwargs)
            if "switch" in argv:
                writes.append(argv)
                raise subprocess.TimeoutExpired(argv, 30)
            return result

        with patch("subprocess.run", side_effect=interrupt):
            with self.assertRaises(subprocess.TimeoutExpired) as error:
                git.switch_branch(self.root, "topic", branch="main", expected=head,
                                  target_head=head)
        self.assertEqual(len(writes), 1)
        self.assertEqual(getattr(error.exception, "after"), ("topic", head))
        self.assertEqual(getattr(error.exception, "status"), b"")

    def test_dirty_after_initial_head_query_blocks_branch_command(self):
        head = self.commit()
        real_run = subprocess.run
        pending = self.root / "pending"
        writes = []

        def dirty_after_query(argv, **kwargs):
            if "branch" in argv:
                writes.append(argv)
            result = real_run(argv, **kwargs)
            if "HEAD^{commit}" in argv and not pending.exists():
                pending.write_bytes(b"local")
            return result

        with patch("subprocess.run", side_effect=dirty_after_query):
            with self.assertRaisesRegex(ValueError, "dirty worktree"):
                git.create_branch(self.root, "late", branch="main", expected=head)
        self.assertEqual(writes, [])
        self.assertEqual(pending.read_bytes(), b"local")
        self.assertEqual(git.resolve_commit(self.root), head)
        self.assertIsNone(git.resolve_commit(self.root, "late"))

    def test_drift_after_head_query_stops_creation(self):
        head = self.commit()
        real_run = subprocess.run
        changed = []

        def advance(argv, **kwargs):
            result = real_run(argv, **kwargs)
            if "HEAD^{commit}" in argv and not changed:
                changed.append(self.commit())
            return result

        with patch("subprocess.run", side_effect=advance), self.assertRaises(ValueError):
            git.create_branch(self.root, "late", branch="main", expected=head)
        self.assertEqual(git.resolve_commit(self.root), changed[0])
        self.assertIsNone(git.resolve_commit(self.root, "late"))

    def test_removal_drift_keeps_reassigned_worktree(self):
        head = self.commit()
        path = self.root.parent / "linked"
        self.git("worktree", "add", "-q", "-b", "topic", path)
        real_run = subprocess.run
        changed = []

        def reassign(argv, **kwargs):
            result = real_run(argv, **kwargs)
            if kwargs.get("cwd") == str(path) and "HEAD^{commit}" in argv and not changed:
                changed.append(True)
                fixture_git(path, "switch", "-q", "-c", "other")
            return result

        with patch("subprocess.run", side_effect=reassign), self.assertRaises(ValueError):
            git.remove_worktree(self.root, path, "topic", branch="main", expected=head,
                                target_head=head)
        self.assertEqual(git.current_branch(path), "other")

    def test_resolve_only_runs_local_revision_query(self):
        self.assertIsNone(git.resolve_commit(self.root))
        head = self.commit()
        with patch.dict(os.environ, GIT_DIR="/missing"), patch(
            "subprocess.run", wraps=subprocess.run
        ) as calls:
            self.assertEqual(git.resolve_commit(self.root, "main"), head)
        calls.assert_called_once()
        self.assertIn("rev-parse", calls.call_args.args[0])
        self.assertEqual(calls.call_args.kwargs["env"]["GIT_OPTIONAL_LOCKS"], "0")
        self.assertIsNone(git.resolve_commit(self.root, "--help"))
        with self.assertRaises(subprocess.CalledProcessError):
            git.resolve_commit(self.root.parent)

    def test_ancestry_distinguishes_failure_and_ignores_replacements(self):
        first = self.commit()
        second = self.commit()
        self.git("replace", second, first)
        self.assertTrue(git.is_ancestor(self.root, first, second))
        self.assertFalse(git.is_ancestor(self.root, second, first))
        with self.assertRaises(subprocess.CalledProcessError):
            git.is_ancestor(self.root, first, "missing")

    def test_branch_names_are_literal(self):
        self.assertTrue(git.valid_branch_name(self.root, "topic/a"))
        for name in ("HEAD", "-bad", "bad..name", "@{-1}", ""):
            self.assertFalse(git.valid_branch_name(self.root, name))

    def test_linked_detached_worktree_shares_repository(self):
        self.assertEqual(git.current_branch(self.root), "main")
        self.commit()
        other = self.root.parent / "linked tree"
        self.git("worktree", "add", "-q", "--detach", other)
        self.assertIsNone(git.current_branch(other))
        self.assertEqual(git.common_dir(other), str(self.root / ".git"))
        entries = git.worktrees(other).split(b"\0\0")
        self.assertEqual(len(entries), 3)
        self.assertIn(b"branch refs/heads/main", entries[0])
        self.assertIn(b"worktree " + os.fsencode(other) + b"\0", entries[1])

    def test_status_scope_ignored_untracked_and_rename(self):
        (self.root / ".gitignore").write_text("ignored\n")
        (self.root / "old").touch()
        self.git("add", ".")
        self.commit()
        self.git("mv", "old", "new")
        for name in ("ignored", "-a*\n", "-ab\n"):
            (self.root / name).touch()
        self.assertEqual(git.status(self.root, paths=["-a*\n"]), b"?? -a*\n\0")
        self.assertEqual(git.status(self.root, untracked=False), b"R  new\0old\0")
        raw = git.status(self.root, ignored=True, renames=False)
        self.assertIn(b"!! ignored\0", raw)
        self.assertIn(b"D  old\0", raw)
        self.assertNotIn(b"ignored", git.status(self.root))

    def test_index_preserves_stage_and_raw_names(self):
        name = "a\tb\n"
        (self.root / name).touch()
        self.git("add", name)
        self.assertEqual(git.index(self.root), b"a\tb\n\0")
        self.assertEqual(git.index(self.root, stage=True, paths=[name]),
                         self.git("ls-files", "-s", "-z"))
        self.assertEqual(git.index(self.root, paths=["missing"]), b"")

    def test_binary_diff_preserves_index_worktree_and_refs(self):
        path = self.root / "binary data"
        path.write_bytes(b"\0original")
        self.git("add", ".")
        base = self.commit()
        path.write_bytes(b"\0staged")
        self.git("add", ".")
        path.write_bytes(b"\0working")
        index = self.root / ".git/index"
        before = index.read_bytes(), index.stat().st_mtime_ns, self.git("show-ref")
        for cached in (False, True):
            flags = ["--cached"] if cached else []
            expected = self.git("diff", "--no-ext-diff", "--no-textconv", "--binary", *flags)
            self.assertIn(b"GIT binary patch", expected)
            self.assertEqual(git.diff(self.root, cached=cached), expected)
        self.assertEqual(git.diff(self.root, paths=["absent"]), b"")
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns, self.git("show-ref")))
        self.assertEqual(path.read_bytes(), b"\0working")
        tip = self.commit()
        self.assertEqual(git.diff(self.root, base=base, target=tip),
                         self.git("diff", "--binary", base, tip))
        with self.assertRaises(ValueError):
            git.diff(self.root, base="--output=unsafe")

    def test_recovery_inventory_matches_legacy_paths_and_index_digest(self):
        (self.root / ".gitignore").write_text("*.tmp\n")
        (self.root / "old\nname").write_text("tracked")
        self.git("add", ".")
        self.commit()
        self.git("mv", "--", "old\nname", "-new\tname")
        (self.root / ".sdd").mkdir()
        for name in ("a *\n", ".sdd/空 格.tmp", "outside.tmp"):
            (self.root / name).touch()

        # recovery/preflight.py inspect_checkout includes ignored files only under .sdd.
        def paths(raw):
            return {entry[3:] for entry in raw.split(b"\0") if entry}

        legacy = paths(self.git("status", "--porcelain=v1", "--no-renames", "-z", "-uall"))
        ignored = self.git("ls-files", "--others", "--ignored", "--exclude-standard",
                           "-z", "--", ".sdd")
        legacy.update(filter(None, ignored.split(b"\0")))
        ordinary = paths(git.status(self.root, renames=False))
        scoped = paths(git.status(self.root, paths=[".sdd"], ignored=True, renames=False))
        self.assertEqual(ordinary | scoped, legacy)
        self.assertEqual(legacy, {b"old\nname", b"-new\tname", b"a *\n",
                                  ".sdd/空 格.tmp".encode()})
        self.assertNotEqual(ordinary, legacy)
        self.assertNotEqual(paths(git.status(self.root, ignored=True, renames=False)), legacy)
        expected = sha256(self.git("ls-files", "-s", "-z")).hexdigest()
        self.assertEqual(sha256(git.index(self.root, stage=True)).hexdigest(), expected)
        self.assertNotEqual(sha256(git.index(self.root)).hexdigest(), expected)

    def test_chapter_review_matches_legacy_binary_patch_and_digest(self):
        binary = self.root / "data\tfile\n"
        binary.write_bytes(b"\0before")
        (self.root / "old name").write_bytes(b"move me")
        self.git("add", ".")
        base = self.commit()
        self.git("mv", "old name", "new\nname")
        binary.write_bytes(b"\0after\xff")
        self.git("add", ".")
        tree = self.git("write-tree").decode().strip()
        binary.write_bytes(b"\0unstaged")

        # production/build/chapters.py admit hashes the staged tree against the base.
        legacy = self.git("diff", "--no-relative", "--ignore-submodules=none",
                          "--no-ext-diff", "--no-textconv", "--binary", base, tree)
        self.assertIn(b"GIT binary patch", legacy)
        self.assertIn(b"rename from old name", legacy)
        patch_bytes = git.diff(self.root, base=base, target=tree)
        self.assertEqual(patch_bytes, legacy)
        expected = sha256(legacy).hexdigest()
        self.assertEqual(sha256(patch_bytes).hexdigest(), expected)
        self.assertNotEqual(sha256(git.diff(self.root, base=base)).hexdigest(), expected)
        self.assertNotEqual(git.diff(self.root, base=base, target=tree, renames=False), legacy)

    def test_diff_inherits_disabled_renames_unless_overridden(self):
        self.git("config", "diff.renames", "false")
        (self.root / "old").write_bytes(b"move me")
        self.git("add", "old")
        base = self.commit()
        self.git("mv", "old", "new")
        tree = self.git("write-tree").decode().strip()
        legacy = self.git("diff", "--no-relative", "--ignore-submodules=none",
                          "--no-ext-diff", "--no-textconv", "--binary", base, tree)
        self.assertIn(b"deleted file mode", legacy)
        actual = git.diff(self.root, base=base, target=tree)
        self.assertEqual(sha256(actual).digest(), sha256(legacy).digest())
        self.assertEqual(actual, legacy)
        forced = git.diff(self.root, base=base, target=tree, renames=True)
        self.assertIn(b"rename from old", forced)

    def test_diff_outside_repository_does_not_compare_loose_files(self):
        outside = self.root.parent
        for name in ("one", "two"):
            (outside / name).touch()
        with self.assertRaises(subprocess.CalledProcessError):
            git.diff(outside, paths=["one", "two"])


class FixtureIsolationTests(IsolatedGitTestCase):
    def test_chapter_digest_ignores_host_diff_prefix_config(self):
        with tempfile.TemporaryDirectory() as home:
            (Path(home) / ".gitconfig").write_text("[diff]\n    noprefix = true\n")
            with patch.dict(os.environ, HOME=home, XDG_CONFIG_HOME=home):
                QueryTests("test_chapter_review_matches_legacy_binary_patch_and_digest").debug()

    def test_inherited_git_environment_cannot_redirect_fixture_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp).resolve()
            metadata = host / ".git"

            def host_git(*args):
                return fixture_git(host, *args)

            host_git("init", "-q", "-b", "host")
            host_git("config", "user.name", "Host")
            host_git("config", "user.email", "host@example.org")
            (host / "sentinel").touch()
            host_git("add", "sentinel")
            host_git("commit", "-qm", "sentinel")

            def snapshot():
                return (
                    (metadata / "config").read_bytes(),
                    (metadata / "HEAD").read_bytes(),
                    host_git("show-ref"),
                    (metadata / "index").read_bytes(),
                )

            before = snapshot()
            with patch.dict(os.environ, GIT_DIR=str(metadata), GIT_WORK_TREE=str(host),
                            GIT_INDEX_FILE=str(metadata / "index")):
                try:
                    GitTests("test_temp_repo").debug()
                    QueryTests("test_binary_diff_preserves_index_worktree_and_refs").debug()
                finally:
                    self.assertEqual(before, snapshot())
