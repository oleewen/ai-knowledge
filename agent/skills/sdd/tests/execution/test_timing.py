import tempfile
import unittest
from pathlib import Path

from scripts.lib import timing


class Timing(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "events.db"

    def event(self, action, second, ticket, stage="implement", attempt=1, candidate="a"*40):
        timing.record(self.db, action, "run-1", ticket, stage, attempt, candidate,
                      wall=100 + second, monotonic=50 + second)

    def span(self, ticket, stage, start, end):
        self.event("start", start, ticket, stage)
        self.event("ok", end, ticket, stage)

    def test_overlap_waits_and_unknown_gap(self):
        self.span("01", "implement", 0, 10)
        self.span("02", "test", 5, 15)
        for i, stage in enumerate(("approval", "dependency", "resource", "rework")):
            self.span("02", stage, 16 + i, 17 + i)
        report = timing.report(self.db, "run-1")
        self.assertEqual(report["work"], 16)
        self.assertEqual(report["unknown"], 1)
        for stage in ("approval", "dependency", "resource", "rework"):
            self.assertEqual(report["stages"][stage], 1)

    def test_resume_and_missing_boundaries(self):
        self.event("start", 0, "01")
        self.event("start", 1, "01")
        self.event("ok", 10, "01")
        self.event("ok", 12, "01")
        self.span("02", "test", 5, 15)
        self.event("start", 17, "01", attempt=2)
        self.event("ok", 20, "01", attempt=2, candidate="b"*40)
        result = timing.report(self.db, "run-1")
        self.assertEqual(result["work"], 15)
        self.assertEqual(result["stages"]["implement"], 10)
        self.assertEqual(result["unknown"], 5)
        self.assertEqual(result["incomplete"], 2)
        self.assertIsNone(result["ticket_to_acceptance"])

    def test_command_handoff_and_closed_fields(self):
        import json
        import subprocess
        import sys

        def command(*args):
            cli = Path(__file__).resolve().parents[2] / "scripts/sdd.py"
            return subprocess.run([sys.executable, "-B", cli, "timing", *args],
                                  env={"PRIVATE": "secret-value"}, capture_output=True)

        identity = ("run-1", "02", "review", "1", "b"*40)
        for action in ("start", "ok"):
            result = command(action, self.db, *identity)
            self.assertEqual(result.returncode, 0, result.stderr)
        for extra in ("--token=secret-value", "raw dialogue"):
            rejected = command("start", self.db, *identity, extra)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertNotIn(extra.encode(), rejected.stderr)
        output = command("report", self.db, "run-1")
        self.assertEqual(json.loads(output.stdout)["events"][0]["result"], "ok")
        for sensitive in (b"secret-value", b"raw dialogue"):
            self.assertNotIn(sensitive, self.db.read_bytes() + output.stdout)
        self.assertNotEqual(command("start", self.db.parent, *identity).returncode, 0)
        self.assertEqual(command("report", self.db, "run-1").stdout, output.stdout)

    def test_run_windows(self):
        self.span("-", "to-spec", 0, 3)
        self.span("02", "implement", 5, 8)
        self.span("-", "acceptance", 8, 10)
        self.span("-", "cleanup", 12, 14)
        result = timing.report(self.db, "run-1")
        self.assertEqual(result["spec_to_acceptance"], 10)
        self.assertEqual(result["ticket_to_acceptance"], 5)
        self.assertEqual(result["post_acceptance"], 4)
