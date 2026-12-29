"""Real publish points and consumer files at the reset and upgrade APIs."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from modules.knowledge.distribution import installation as install, upgrade


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), "-c", "user.name=test",
                                    "-c", "user.email=t@example.invalid", *args], text=True).strip()


class Protection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name).resolve() / "source"
        self.layer = self.source / "application"
        self.repo = self.source.parent / "repo"
        self.doc = self.repo / "docs"
        self.doc.mkdir(parents=True)
        self.layer.mkdir(parents=True)
        git(self.source, "init", "-q")
        for name in ("README.md", "INDEX-GUIDE.md", "STABLE.md", "knowledge/README.md"):
            path = self.layer / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"original\n")
        self.publish(1)
        (self.doc / "DESIGN.md").write_bytes((self.layer / "DESIGN.md").read_bytes())
        self.cfg = self.repo / ".docsconfig"
        self.cfg.write_bytes((f"LIBRARY_ID=test\r\nSOURCE={self.source}\r\nDOC_DIR=docs\r\n"
                              "KNOWLEDGE_TYPE=application\r\nBASELINE_VERSION=2026.1228.1\r\n"
                              f"BASELINE_COMMIT={git(self.source, 'rev-parse', 'HEAD')}\r\n"
                              "# local\r\nOPTION=keep  \r\n").encode())
        self.protected = ("knowledge/overview/notes.md", "notes/overview/input.md",
                          "knowledge/business/chapters/a.md", "knowledge/business/OLD.md",
                          "adr/a.md", "domains/tmp.md", "application-slots/a", "knowledge-links.yaml",
                          "generated/unknown", "STABLE.md", "unknown.md", "TODO-LIST.md")
        for name in self.protected:
            path = self.doc / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"[U] keep\r\n")

    def publish(self, number):
        version = f"2026.1228.{number}"
        for layer in ("application", "enterprise", "system", "business"):
            path = self.source / layer
            path.mkdir(exist_ok=True)
            (path / "DESIGN.md").write_text(f"version: {version}\n")
        git(self.source, "add", ".")
        extra = ["-m", "KB-Cutover: 1"] if number == 1 else []
        git(self.source, "commit", "-qm", f"docs-publish: version {version}", *extra)
        self.options = dict(source=self.source, version=version, mode="full")

    def snapshot(self):
        return {str(p.relative_to(self.repo)): p.read_bytes()
                for p in self.repo.rglob("*") if p.is_file() and ".git" not in p.parts}

    def test_partial_reset_preserves_pending_overview_and_repairs_missing_only(self):
        expected = self.snapshot()
        for level, names in (("generated", ["INDEX-GUIDE.md"]),
                             ("structure", ["README.md", "knowledge/README.md"])):
            plan = install.preview_reset_library(self.repo, level=level)
            self.assertCountEqual(plan["impact"], ["docs/" + name for name in names])
            self.assertIn("knowledge-body", plan["retained"])
            install.reset_library(self.repo, level=level, approve=install.approval_digest(plan))
            expected.update({"docs/" + name: b"original\n" for name in names})
            self.assertEqual(self.snapshot(), expected)
        (self.doc / "INDEX-GUIDE.md").write_bytes(b"external")
        self.assertEqual(install.preview_reset_library(self.repo, level="structure")["impact"], [])

    def apply(self):
        plan = upgrade.preview_library_upgrade(self.repo, **self.options)
        return upgrade.apply_library_upgrade(self.repo, **self.options,
                                             approve=upgrade.library_approval_digest(plan))

    def test_upstream_removal_keeps_consumer_content(self):
        git(self.source, "mv", "application/STABLE.md", "application/OTHER.md")
        self.publish(2)
        self.options["mode"] = "incremental"
        plan = upgrade.preview_library_upgrade(self.repo, **self.options)
        self.assertIn("STABLE.md", plan["retained_removed"])
        self.apply()
        self.assertEqual((self.doc / "STABLE.md").read_bytes(), b"[U] keep\r\n")

    def test_upgrade_rechecks_local_edits(self):
        self.publish(2)
        plan = upgrade.preview_library_upgrade(self.repo, **self.options)
        (self.doc / "README.md").write_bytes(b"external")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            upgrade.apply_library_upgrade(self.repo, **self.options,
                                          approve=upgrade.library_approval_digest(plan))
        self.assertEqual(self.snapshot(), before)

    def test_full_upgrade_preserves_local_content_and_config_bytes(self):
        for name in self.protected:
            path = self.layer / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"upstream")
        (self.doc / "README.md").write_bytes(b"local")
        design = self.doc / "DESIGN.md"
        design.write_bytes(b"version: 2026.1228.1\r\n# local\r\nversion: example\r\n")
        expected = self.snapshot()
        previous = git(self.source, "rev-parse", "HEAD").encode()
        self.publish(2)
        result = self.apply()
        self.assertEqual(self.cfg.read_bytes(), expected[".docsconfig"])
        upgrade.accept_library_upgrade(self.repo, approve=result["accept_digest"])
        expected[".docsconfig"] = expected[".docsconfig"].replace(
            previous, result["commit"].encode()).replace(b"1228.1", b"1228.2")
        expected["docs/DESIGN.md"] = b"version: 2026.1228.2\r\n# local\r\nversion: example\r\n"
        expected["docs/knowledge/README.md"] = expected["docs/INDEX-GUIDE.md"] = b"original\n"
        self.assertEqual(self.snapshot(), expected)

    def test_dirty_and_ignored_conflicts_block_reset_and_upgrade(self):
        self.publish(2)
        git(self.repo, "init", "-q")
        (self.repo / ".gitignore").write_text("docs/README.md\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "clean")
        for filename in ("untracked", "docs/README.md"):
            with self.subTest(filename=filename):
                (self.repo / filename).write_text("local")
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    install.preview_reset_library(self.repo, level="structure")
                with self.assertRaises(ValueError):
                    upgrade.preview_library_upgrade(self.repo, **self.options)
                self.assertEqual(self.snapshot(), before)
                git(self.repo, "add", "-f", filename)
                git(self.repo, "commit", "-qm", "clean")

    def test_reset_and_upgrade_reject_source_drift_after_preview(self):
        self.publish(2)
        reset = install.preview_reset_library(self.repo, level="generated")
        plan = upgrade.preview_library_upgrade(self.repo, **self.options)
        (self.layer / "INDEX-GUIDE.md").write_bytes(b"dirty")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            install.reset_library(self.repo, level="generated", approve=install.approval_digest(reset))
        with self.assertRaises(ValueError):
            upgrade.apply_library_upgrade(self.repo, **self.options,
                                          approve=upgrade.library_approval_digest(plan))
        self.assertEqual(self.snapshot(), before)

    def test_accept_preserves_external_edit_and_restores_other_batch_files(self):
        self.publish(2)
        expected = self.snapshot()
        applied = self.apply()
        (self.doc / "README.md").write_bytes(b"external")
        expected["docs/README.md"] = b"external"
        with self.assertRaises(ValueError):
            upgrade.accept_library_upgrade(self.repo, approve=applied["accept_digest"])
        self.assertEqual(self.snapshot(), expected)

    def test_legacy_batch_only_checks_baseline(self):
        from modules.knowledge.distribution import batch

        (self.doc / "README.md").write_bytes(b"local")
        before = self.snapshot()
        stage = self.repo.parent / "stage"
        args = self.repo, self.source, self.options["version"], git(self.source, "rev-parse", "HEAD"), stage
        self.publish(2)
        args += (self.options["version"], git(self.source, "rev-parse", "HEAD"), "full")
        batch.run("check", *args)
        for action in ("prepare", "commit"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(ValueError, "kb-upgrade"):
                    batch.run(action, *args)
                self.assertFalse(stage.exists())
                self.assertEqual(self.snapshot(), before)

    def test_clean_git_accepts_only_the_planned_changes(self):
        (self.doc / "README.md").write_bytes(b"original\n")
        git(self.repo, "init", "-q")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "clean")
        (self.layer / "README.md").write_bytes(b"new")
        self.publish(2)
        applied = self.apply()
        upgrade.accept_library_upgrade(self.repo, approve=applied["accept_digest"])
        self.assertEqual((self.doc / "README.md").read_bytes(), b"new")
        self.assertIn(b"BASELINE_VERSION=2026.1228.2", self.cfg.read_bytes())

    def test_conflicting_template_blocks_apply_before_backup(self):
        (self.doc / "README.md").write_bytes(b"local")
        (self.layer / "README.md").write_bytes(b"upstream")
        self.publish(2)
        before = self.snapshot()
        for mode in ("full", "incremental"):
            self.options["mode"] = mode
            plan = upgrade.preview_library_upgrade(self.repo, **self.options)
            self.assertEqual(plan["conflicts"], ["README.md"])
            with self.assertRaisesRegex(ValueError, "README.md"):
                self.apply()
            self.assertEqual(self.snapshot(), before)
            self.assertFalse(list(self.repo.parent.glob(".kb-backup-*")))

    def test_design_front_matter_only(self):
        design = self.doc / "DESIGN.md"
        original = b"---\r\ntitle: T\r\nversion: 2026.1228.1  \r\n---\r\n~~~\r\nversion: example\r\n~~~\r\n"
        design.write_bytes(original)
        self.publish(2)
        applied = self.apply()
        self.assertEqual(design.read_bytes(), original)
        upgrade.accept_library_upgrade(self.repo, approve=applied["accept_digest"])
        self.assertEqual(design.read_bytes(), original.replace(b"1228.1", b"1228.2"))

    def test_reset_rejects_new_file_after_preview(self):
        plan = install.preview_reset_library(self.repo, level="structure")
        (self.doc / "README.md").write_bytes(b"external")
        before = self.snapshot()
        with self.assertRaises(ValueError):
            install.reset_library(self.repo, level="structure", approve=install.approval_digest(plan))
        self.assertEqual(self.snapshot(), before)

    def test_source_example_survives_apply_and_accept(self):
        self.publish(2)
        path = self.layer / "DESIGN.md"
        data = b"---\nversion: 2026.1228.2\n---\n~~~\nversion: example\n~~~\n"
        path.write_bytes(data)
        git(self.source, "commit", "--amend", "-qa", "--no-edit")
        applied = self.apply()
        self.assertEqual((self.doc / "DESIGN.md").read_bytes(), data.replace(b"1228.2", b"1228.1"))
        upgrade.accept_library_upgrade(self.repo, approve=applied["accept_digest"])
        self.assertEqual((self.doc / "DESIGN.md").read_bytes(), data)
