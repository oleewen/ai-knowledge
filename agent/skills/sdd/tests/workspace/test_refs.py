import unittest

from execution import test_ownership
from workspace.test_workspace import snapshot
from scripts.lib.workspace import WorkspaceError, resolve_feature


class TicketReferences(unittest.TestCase):
    def setUp(self):
        self.cli = test_ownership.Ownership()
        self.cli.setUp()
        self.addCleanup(self.cli.doCleanups)
        self.first = self.cli.ticket()
        self.second = self.cli.ticket("02")

    def test_commands_reject_conflicting_ticket_before_writing(self):
        self.cli.token = self.cli.call(*self.cli.acquire)["token"]
        before = snapshot(self.cli.root)
        claim = ["--worker", "w", "--base", "abc", *test_ownership.version(self.first)]
        for action, flags in (
            ("claim", claim),
            ("update", ["--worker", "w", "--from", "claimed", "--to", "working",
                        "--mtime-ns", "1", "--sha256", "abc"]),
            ("baseline", ["--workspace", self.cli.root, "--evidence", "test"]),
            ("recover", []),
        ):
            with self.subTest(action=action):
                result = self.cli.call(action, self.first, "02", *flags, fail=True)
                self.assertIn("工单引用冲突", result["errors"][0]["message"])
                self.assertEqual(snapshot(self.cli.root), before)
        self.cli.call("claim", self.first, "01", *claim)

    def test_same_feature_does_not_hide_conflicting_ticket_paths(self):
        for source in ("context", "associated"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(WorkspaceError, "工单引用冲突"):
                    resolve_feature(self.cli.root, explicit=self.first, **{source: self.second})
                self.assertEqual(resolve_feature(self.cli.root, explicit=self.first,
                                                 **{source: self.first}), self.cli.feature)
