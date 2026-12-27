"""Legacy references must survive until every spelling has been migrated."""
import unittest

import test_migration_plan as fixtures


class ConsumerPaths(unittest.TestCase):
    def setUp(self):
        self.tree = fixtures.MigrationTests()
        self.tree.setUp()
        self.addCleanup(self.tree.doCleanups)
        self.old, _ = self.tree.managed()
        self.tree.claim("rules", "coding")
        self.doc = self.tree.home / ".codex/AGENTS.md"

    def test_global_dot_reference_keeps_managed_leaf(self):
        self.assertEqual([self.old], self.tree.plan()["delete"])
        self.tree.put(self.doc, b"~/.agents/rules/./CONVENTIONS.md\n"
                                b"~/.agents/rules/./coding/java-guidelines.md")
        plan = self.tree.plan()
        self.assertNotIn(self.old, plan["delete"])
        self.assertEqual("pending-consumer", plan["keep"][self.old])
        self.assertEqual([str(self.doc)], plan["consumers"]["rules/CONVENTIONS.md"])

    def test_project_ide_and_skill_references_use_store_paths(self):
        project = self.tree.home / "project"
        doc = self.tree.put(project / "AGENTS.md", b"~/.codex/rules/CONVENTIONS.md")
        skill = self.tree.put(self.tree.store / "skills/demo/SKILL.md",
                              b"$AGENT_HOME//./rules//coding/../coding/java-guidelines.md")
        plan = self.tree.plan(target=project)
        self.assertEqual([str(doc)], plan["consumers"]["rules/CONVENTIONS.md"])
        self.assertEqual([str(skill)], plan["consumers"][self.old])
        self.assertNotIn(self.old, plan["delete"])

    def test_skill_ide_aliases_protect_only_referenced_legacy_paths(self):
        skill = self.tree.store / "skills/demo/SKILL.md"
        for ide in ("codex", "claude", "cursor", "trae", "workbuddy", "kiro"):
            for root in ("~", self.tree.home):
                with self.subTest(ide=ide, root=root):
                    ref = f"{root}/.{ide}/rules/./coding/java-guidelines.md"
                    self.tree.put(skill, ref.encode())
                    plan = self.tree.plan()
                    self.assertNotIn(self.old, plan["delete"])
                    self.assertEqual("pending-consumer", plan["keep"][self.old])
                    self.assertEqual([str(skill)], plan["consumers"][self.old])
        self.tree.put(skill, b"~/.codex/modules/core/engineering/contracts/coding/java-guidelines.md")
        self.assertEqual([self.old], self.tree.plan()["delete"])

    def test_parent_directory_and_escape_cannot_authorize_cleanup(self):
        for ref in ("rules/coding/..", "rules/../../unknown", "rules//coding/./..//coding"):
            with self.subTest(ref=ref):
                self.tree.put(self.doc, f"~/.agents/{ref}".encode())
                self.assertNotIn(self.old, self.tree.plan()["delete"])

    def test_canonical_occurrence_cannot_release_unmapped_alias(self):
        import migration_instructions

        self.tree.put(self.doc, f"~/.agents/{self.old} ~/.agents/rules/./coding/java-guidelines.md".encode())
        plan = self.tree.plan()
        docs = migration_instructions.preview(plan, self.tree.store, self.tree.home)
        self.assertNotIn([str(self.doc), self.old], docs["migrated_refs"])
        self.assertNotIn(self.old, plan["delete"])

    def test_parent_after_symlink_cannot_be_collapsed_lexically(self):
        directory = self.tree.store / "rules/coding/sub"
        directory.mkdir()
        (self.tree.store / "rules/alias").symlink_to(directory)
        self.tree.put(self.doc, b"~/.agents/rules/alias/../java-guidelines.md")
        self.assertNotIn(self.old, self.tree.plan()["delete"])

    def test_relative_skill_directory_is_not_a_legacy_reference(self):
        self.tree.put(self.tree.store / "skills/demo/SKILL.md", b"cd ../../; cd ../../../external")
        self.assertEqual([self.old], self.tree.plan()["delete"])
