"""Regression cases for approved partial migrations in a disposable HOME."""
import unittest

import test_migration_cutover as cli


class CutoverScopeTests(unittest.TestCase):
    def setUp(self):
        self.app = cli.CutoverTests()
        self.app.setUp()
        self.addCleanup(self.app.doCleanups)

    def test_installed_unselected_module_stays_out_of_instruction_migration(self):
        app = self.app
        app.legacy()
        other = app.old.with_name("maven-guidelines.md")
        source = (cli.SCRIPTS.parents[2] / cli.NEW).with_name(other.name)
        for path in (other, app.new.with_name(other.name), (app.agent / cli.NEW).with_name(other.name)):
            app.put(path, source.read_bytes())
        kept = b"~/.agents/rules/coding/maven-guidelines.md\n"
        app.put(app.doc, f"~/.agents/{cli.OLD}\n".encode() + kept)
        app.put(app.agent / "modules/core/manifest.yaml",
                b"distribution: {include: [engineering/contracts/coding/java-guidelines.md]}")
        app.invoke("--approve-migration", app.approval(),
                   child=f"cp repo/agent/{cli.NEW} .agents/{cli.NEW}")
        self.assertEqual(f"~/.agents/{cli.NEW}\n".encode() + kept, app.doc.read_bytes())
        self.assertEqual(source.read_bytes(), other.read_bytes())

    def test_project_reference_keeps_managed_ide_entry_reachable(self):
        app = self.app
        app.legacy()
        link = app.home / ".codex/rules"
        link.symlink_to(app.store / "rules")
        app.target = app.home / "project"
        reference = f"~/.codex/{cli.OLD}\n".encode()
        project = app.put(app.target / "AGENTS.md", reference)
        original = app.old.read_bytes()

        app.invoke("--approve-migration", app.approval(), child=app.install)

        self.assertIn(cli.NEW, app.doc.read_text())
        self.assertEqual(reference, project.read_bytes())
        self.assertEqual(original, app.old.read_bytes())
        self.assertTrue(link.is_symlink())
        self.assertEqual(original, (app.home / ".codex" / cli.OLD).read_bytes())

    def test_unmigrated_reference_in_mixed_global_document_keeps_entry(self):
        app = self.app
        link = app.legacy()
        kept = f"~/.cursor/{cli.OLD}\n".encode()
        app.put(app.doc, f"~/.agents/{cli.OLD}\n".encode() + kept)
        original = app.old.read_bytes()

        app.invoke("--approve-migration", app.approval(), child=app.install)

        self.assertEqual(f"~/.agents/{cli.NEW}\n".encode() + kept, app.doc.read_bytes())
        self.assertTrue(link.is_symlink())
        self.assertEqual(original, (link.parent / cli.OLD).read_bytes())
