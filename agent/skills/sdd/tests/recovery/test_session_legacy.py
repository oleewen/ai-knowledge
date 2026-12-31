"""B15: ordinary legacy dispatch, without a session or execution baseline."""
import json
import unittest

from execution import test_ownership
from recovery import test_recovery
from tickets import test_tickets


class LegacyDispatch(unittest.TestCase):
    setUp = test_ownership.Ownership.setUp
    git = test_recovery.RecoveryFixture.git
    call = test_ownership.Ownership.call
    invoke = test_ownership.Ownership.invoke
    ticket = test_tickets.Tickets.ticket
    write = test_tickets.Tickets.write
    record = test_tickets.Tickets.record

    def test_six_tickets(self):
        repo = self.root / "integration"
        repo.mkdir()
        self.git(repo, "init", "-q", "-b", "integration")
        self.git(repo, "-c", "user.email=test@example.org", "-c", "user.name=Test",
                 "commit", "--allow-empty", "-qm", "fixture")
        base = self.git(repo, "rev-parse", "HEAD")
        self.issues = self.feature / "issues"
        for key in ("01", "02", "03"):
            self.record(key)
        ticket = self.ticket("04", ["03"])
        self.ticket("05", ["04"])
        self.ticket("06", ["02", "05"])
        self.token = self.call(*self.acquire[:-1], repo)["token"]
        self.call("claim", self.feature, "04", "--worker", "worker-04",
                  "--base", base, "--branch", "integration", *test_ownership.version(ticket))
        self.token = ""
        for path in (self.feature / ".sdd-owner", repo / ".sdd-writer"):
            old = json.loads(path.read_text())
            old.pop("session")
            path.write_text(json.dumps(old))
        draft = repo / "delivery.md"
        draft.write_text("保留")
        before = test_ownership.version(draft)
        args = ["session-recover", self.feature, "--owned", draft]
        plan = self.call(*args)
        self.assertEqual(plan["active"], ["04"])
        option = [*args, "--approve", plan["digest"]]
        self.call(*option, race=True)
        status = self.call("status", self.feature)
        self.assertEqual(status["ready"], ["04"])
        self.assertEqual(status["waiting"], {"05": ["04"], "06": ["05"]})
        self.assertEqual(status["dependencies"]["06"], ["02", "05"])
        self.assertEqual(status["statuses"], {
            "01": "resolved", "02": "resolved", "03": "resolved",
            "04": "pending", "05": "pending", "06": "pending"})
        self.assertEqual(test_ownership.version(draft), before)
        self.assertEqual(self.git(repo, "rev-parse", "HEAD"), base)
