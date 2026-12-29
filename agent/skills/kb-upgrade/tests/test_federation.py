"""Disposable four-repository rehearsal with the e-commerce chapter graph."""
from importlib import import_module
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from modules.knowledge.authoring.production.build import chapters
from modules.knowledge.distribution import model
from modules.knowledge.distribution.tests.test_protection import git

entry = import_module("skills.kb-upgrade.scripts.federation")
EXAMPLE = Path(__file__).resolve().parents[4] / "examples/ecommerce"
LAYERS = ("enterprise", "business", "system", "application")


def commit(repo, message, *args):
    git(repo, "add", ".")
    git(repo, "commit", "-qm", message, *args)
    return git(repo, "rev-parse", "HEAD")


class Federation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="kb-rehearsal-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        source = self.root / "source"
        schema = source / model.SCHEMA
        schema.parent.mkdir(parents=True)
        git(source, "init", "-qb", "main")
        for layer in LAYERS:
            (source / layer).mkdir()
            (source / layer / "DESIGN.md").write_text("version: 2026.1228.1\n")
        target = json.loads(model.TOOL.read_bytes())
        # A separate legacy lineage with a different entity layout.
        legacy = dict(target, version="definitions-99", path="legacy/" + target["path"])
        schema.write_text(json.dumps(legacy))
        baseline = commit(source, "docs-publish: version 2026.1228.1", "-m", "KB-Cutover: 1")
        schema.write_bytes(model.TOOL.read_bytes())
        self.target = commit(source, "model only")
        self.pins = {}
        for layer in LAYERS:
            repo = self.root / layer
            shutil.copytree(EXAMPLE / layer, repo / "docs")
            shutil.copy(source / layer / "DESIGN.md", repo / "docs")
            (repo / ".docsconfig").write_text(
                f"LIBRARY_ID={layer}\nSOURCE={source}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n"
                f"BASELINE_VERSION=2026.1228.1\nBASELINE_COMMIT={baseline}\nOPTION=keep\n"
                f"MODEL_VERSION=definitions-99\nMODEL_COMMIT={baseline}\nMODEL_SHA256={model.digest(legacy)}\n")
            git(repo, "init", "-qb", "main")
            self.pins[layer] = commit(repo, "before")

    def snapshot(self):
        return {str(p.relative_to(self.root)): (p.stat().st_mtime_ns, p.stat().st_mode, p.read_bytes())
                for p in self.root.rglob("*") if p.is_file()}

    def test_model_only_requires_all_libraries_review_and_approval(self):
        before = self.snapshot()
        window = entry.Window(self.root)
        plan = window.preview(self.target)
        self.assertEqual([row["route"] for row in plan["libraries"]], ["federation"] * 4)
        self.assertTrue(all(not row["changes"] for row in plan["libraries"]))
        with self.assertRaises(ValueError):
            window.apply(plan, approve="", review={})
        self.assertEqual(before, self.snapshot())

    def approved(self):
        self.window = entry.Window(self.root)
        self.plan = self.window.preview(self.target)
        review = dict(digest=model.digest(self.plan), reviewer="演练复核人", verdict="pass", unresolved=[])
        self.authorization = dict(review=review, approve=model.digest(dict(plan=self.plan, review=review)))

    def test_switch_publishes_only_verified_graph_and_config(self):
        for layer in LAYERS:
            (self.root / layer / ".docsconfig").chmod(0o600)
        self.approved()
        self.window.apply(self.plan, **self.authorization)
        count = 0
        for layer, pin in self.pins.items():
            repo = self.root / layer
            self.assertEqual(git(repo, "rev-parse", "main^"), pin)
            self.assertEqual(git(repo, "status", "--porcelain"), "")
            self.assertEqual((repo / ".docsconfig").stat().st_mode & 0o777, 0o600)
            self.assertEqual((repo / "docs/DESIGN.md").stat().st_mode & 0o777, 0o644)
            cfg = (repo / ".docsconfig").read_text()
            self.assertIn("OPTION=keep\n", cfg)
            self.assertIn("MODEL_COMMIT=" + self.target, cfg)
            index = json.loads((repo / "derived/index.json").read_bytes())
            count += len(index["entities"])
            self.assertEqual(index["commit"], pin)
        self.assertEqual(count, 31)
        self.assertTrue(all("MODEL_COMMIT=" + self.target in cfg for cfg in self.probe(False)))

    def test_pause_partial_write_crash_leaves_original_batch_retryable(self):
        self.approved()
        before = self.contents()
        program = """
from importlib import import_module
import json, os, sys
window = import_module("skills.kb-upgrade.scripts.federation").Window(sys.argv[1])
def crash(record, stream):
    stream.write('{"plan":')
    stream.flush()
    os._exit(23)
plan, auth = json.loads(input())
json.dump = crash
window.apply(plan, **auth)
"""
        child = subprocess.run([sys.executable, "-B", "-c", program, self.root],
                               input=json.dumps([self.plan, self.authorization]), text=True, timeout=60)
        self.assertEqual(child.returncode, 23)
        self.assertEqual(self.changed(), [])
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.root / "paused").exists())
        self.window = entry.Window(self.root)
        self.assertEqual(self.probe(False), self.probe(True))
        self.window.apply(self.plan, **self.authorization)
        self.assertEqual(self.changed(), list(LAYERS))

    def test_pause_publication_preserves_concurrent_record(self):
        from unittest.mock import patch
        self.approved()
        pending = self.root / "paused"
        dump = json.dump

        def race(record, stream):
            dump(record, stream)
            with pending.open("x") as external:
                external.write("external")

        with patch.object(json, "dump", race), self.assertRaises(FileExistsError):
            self.window.apply(self.plan, **self.authorization)
        self.assertEqual(pending.read_text(), "external")
        self.assertEqual(self.changed(), [])
        self.blocked()

    def test_interruption_blocks_concurrent_access_and_recovers_after_restart(self):
        self.approved()
        before = self.contents()
        program = """
from importlib import import_module
import json, os, sys
window = import_module("skills.kb-upgrade.scripts.federation").Window(sys.argv[1])
def stop(layer, phase):
    if (layer, phase) == ('business', 'verified'):
        print('mixed', flush=True)
        sys.stdin.readline()
        os._exit(23)
plan, auth = json.loads(input())
window.apply(plan, **auth, progress=stop)
"""
        with subprocess.Popen([sys.executable, "-B", "-c", program, self.root],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            child.stdin.write(json.dumps([self.plan, self.authorization]) + "\n")
            child.stdin.flush()
            try:
                self.assertEqual(child.stdout.readline().strip(), "mixed")
                self.assertEqual(self.changed(), ["enterprise", "business"])
                self.blocked()
            finally:
                if child.poll() is None:
                    child.stdin.close()
            self.assertEqual(child.wait(timeout=10), 23)
        self.window = entry.Window(self.root)
        self.blocked()
        self.window.rollback(**self.authorization)
        with self.window.access():
            self.assertEqual(self.changed(), [])
            self.assertEqual(self.contents(), before)
        self.assertEqual(self.probe(True), self.probe(False))

    def probe(self, write):
        with self.window.access(write=write):
            if write:
                git(self.root / "business", "branch", "probe", "main")
            return [git(self.root / layer, "show", "main:.docsconfig") for layer in LAYERS]

    def blocked(self):
        for write in (False, True):
            with self.assertRaises(BlockingIOError):
                self.probe(write)

    def changed(self):
        return [layer for layer, pin in self.pins.items()
                if git(self.root / layer, "rev-parse", "main") != pin]

    def contents(self):
        return {layer: {str(p.relative_to(self.root / layer)): chapters.digest(p.read_bytes())
                        for p in (self.root / layer).rglob("*") if p.is_file() and ".git" not in p.parts}
                for layer in LAYERS}

    def test_index_ahead_of_ref_outage_external_edits_and_retry(self):
        private = self.root / "business/.docsconfig"
        private.chmod(0o600)
        self.approved()
        before = self.contents()

        def stop(layer, phase):
            if (layer, phase) == ("business", "indexed"):
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            self.window.apply(self.plan, **self.authorization, progress=stop)
        self.assertEqual(self.changed(), ["enterprise"])
        self.assertIn(".docsconfig", git(self.root / "business", "diff", "--cached", "--name-only"))
        self.window = entry.Window(self.root)
        self.blocked()
        self.assertEqual(private.stat().st_mode & 0o777, 0o600)
        private.chmod(0o644)
        frozen = self.snapshot()
        with self.assertRaises(ValueError):
            self.window.rollback(**self.authorization)
        self.assertEqual(frozen, self.snapshot())
        private.chmod(0o600)
        missing = self.root / "offline"
        (self.root / "system").rename(missing)
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.window.rollback(**self.authorization)
        self.assertEqual(self.contents()["enterprise"].keys(),
                         before["enterprise"].keys() | self.plan["libraries"][0]["outputs"].keys())
        missing.rename(self.root / "system")
        for name in ("enterprise/.docsconfig", "business/derived/index.json"):
            path = self.root / name
            saved = path.read_bytes()
            path.write_bytes(b"external")
            frozen = self.snapshot()
            with self.assertRaises(ValueError):
                self.window.rollback(**self.authorization)
            self.assertEqual(frozen, self.snapshot())
            self.blocked()
            path.write_bytes(saved)

        def interrupted_restore(layer, phase):
            if (layer, phase) == ("business", "verified"):
                self.blocked()
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            self.window.rollback(**self.authorization, progress=interrupted_restore)
        self.blocked()
        entry.Window(self.root).rollback(**self.authorization)
        self.assertEqual(self.changed(), [])
        self.assertEqual(self.contents(), before)

        for layer in LAYERS:
            mode = (self.root / layer / ".docsconfig").stat().st_mode & 0o777
            self.assertEqual(mode, 0o600 if layer == "business" else 0o644)

    def test_external_change_after_second_stops_before_third(self):
        self.approved()
        path = self.root / "enterprise/.docsconfig"

        def edit(layer, phase):
            if (layer, phase) == ("business", "verified"):
                path.write_bytes(b"external")

        with self.assertRaises(ValueError):
            self.window.apply(self.plan, **self.authorization, progress=edit)
        self.assertEqual(self.changed(), ["enterprise", "business"])
        self.assertEqual(path.read_bytes(), b"external")
        self.blocked()

    def test_missing_unknown_dirty_ignored_link_or_wrong_branch_never_write(self):
        window = entry.Window(self.root)
        repo = self.root / "enterprise"

        def denied():
            before = self.snapshot()
            with self.assertRaises((ValueError, OSError)):
                window.preview(self.target)
            self.assertEqual(before, self.snapshot())

        offline = self.root / "offline"
        repo.rename(offline)
        denied()
        offline.rename(repo)
        lock = repo / ".git/index.lock"
        lock.write_text("busy")
        denied()
        lock.rename(self.root / "saved-lock")
        git(repo, "switch", "-qc", "other")
        denied()
        git(repo, "switch", "-q", "main")
        cfg = repo / ".docsconfig"
        cfg.chmod(0o640)
        denied()
        cfg.chmod(0o644)
        original = cfg.read_bytes()
        cfg.write_bytes(original.replace(b"definitions-99", b"unknown"))
        denied()
        commit(repo, "unknown")
        denied()
        cfg.write_bytes(original)
        link = repo / "link"
        link.symlink_to("docs")
        commit(repo, "link")
        denied()
        link.rename(self.root / "saved-link")
        (repo / ".gitignore").write_text("/derived/\n")
        commit(repo, "ignored")
        denied()

    def test_unresolved_and_stale_approval_never_write(self):
        self.approved()
        before = self.snapshot()
        review = dict(self.authorization["review"], unresolved=["DS"])
        with self.assertRaises(ValueError):
            self.window.apply(self.plan, approve=model.digest(dict(plan=self.plan, review=review)), review=review)
        with self.assertRaises(ValueError):
            self.window.apply(self.plan, review=self.authorization["review"], approve="wrong")
        self.assertEqual(before, self.snapshot())
        repo = self.root / "enterprise"
        git(repo, "commit", "--allow-empty", "-qm", "unapproved")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.window.apply(self.plan, **self.authorization)
        self.assertEqual(before, self.snapshot())

    def test_broken_cross_repository_reference_blocks_preview(self):
        repo = self.root / "application"
        chapter = repo / "docs/knowledge/application/chapters/cancel.md"
        chapter.write_text(chapter.read_text().replace("maps_to: UC-CANCEL", "maps_to: UC-UNKNOWN"))
        commit(repo, "unresolved reference")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "UC-UNKNOWN"):
            entry.Window(self.root).preview(self.target)
        self.assertEqual(before, self.snapshot())


class DevelopmentOnly(unittest.TestCase):
    def test_no_installed_command(self):
        import yaml
        skill = Path(__file__).resolve().parents[1]
        dist = yaml.safe_load((skill / "manifest.yaml").read_text())["distribution"]
        self.assertIn("scripts/federation.py", dist["dev"])
        self.assertNotIn("scripts/federation.py", dist["include"])
        cli = [sys.executable, "-B", skill / "scripts/upgrade.py"]
        self.assertEqual(subprocess.run([*cli, "federation"], capture_output=True).returncode, 2)
