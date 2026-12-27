"""Workspace predictions for a fresh installation under a symlinked parent."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from migration_cutover_journal import Journal


class WorkspaceJournalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        alias = root / "alias"
        alias.symlink_to(root, target_is_directory=True)
        home = root / "fresh"
        self.config = home / ".agents/configs"
        self.args = SimpleNamespace(
            home=home, store=self.config.parent, target=home, agents="", plan_json=None,
            command=["--", "/opt/homebrew/bin/bash", "--workspace", str(alias / "fresh/ws")],
        )

    def begin_install(self):
        journal = Journal(self.args, {"planned": {}}, [], [], set())
        journal.aliases = {}
        journal.begin()
        self.assertFalse(self.args.home.exists())
        self.config.parent.mkdir(parents=True)
        return journal

    def test_predicts_home_relative_workspace_before_home_exists(self):
        journal = self.begin_install()
        self.config.write_bytes(b"WORK_SPACE=~/ws\n")
        journal.capture(True)
        journal.rollback()
        self.assertFalse(self.config.exists())

    def test_preserves_external_config_even_when_it_points_to_same_workspace(self):
        journal = self.begin_install()
        external = f"WORK_SPACE={self.args.home}/ws\n".encode()
        self.config.write_bytes(external)
        with self.assertRaisesRegex(RuntimeError, "unexpected output: .*configs"):
            journal.capture(True)
        journal.rollback()
        self.assertEqual(self.config.read_bytes(), external)
