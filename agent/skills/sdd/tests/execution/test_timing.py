import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.lib import timing


class Timing(unittest.TestCase):
    def setUp(self):
        # Fixtures below use epoch seconds 2..120.
        clock = patch("time.time", return_value=200)
        clock.start()
        self.addCleanup(clock.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "events.db"

    def event(self, action, second, ticket, stage="implementation", attempt=1, candidate="a"*40):
        timing.record(self.db, action, "run-1", ticket, stage, attempt, candidate,
                      wall=100 + second, monotonic=50 + second)

    def span(self, ticket, stage, start, end):
        self.event("start", start, ticket, stage)
        self.event("ok", end, ticket, stage)

    def test_overlap_waits_and_unknown_gap(self):
        self.span("01", "implementation", 0, 10)
        self.span("02", "verification", 5, 15)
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
        self.span("02", "verification", 5, 15)
        self.event("start", 17, "01", attempt=2)
        self.event("ok", 20, "01", attempt=2, candidate="b"*40)
        result = timing.report(self.db, "run-1")
        self.assertEqual(result["work"], 15)
        self.assertEqual(result["stages"]["implementation"], 10)
        self.assertEqual(result["unknown"], 5)
        self.assertEqual(result["incomplete"], 2)
        self.assertIsNone(result["ticket_to_acceptance"])

    def test_command_handoff_and_closed_fields(self):
        import subprocess
        import sys

        config = self.db.parent / ".sdd/config.yaml"
        config.parent.mkdir()
        config.write_text("process_improvement: true")

        def command(*args):
            cli = Path(__file__).resolve().parents[2] / "scripts/sdd.py"
            return subprocess.run([sys.executable, "-B", cli, "timing", *args],
                                  cwd=self.db.parent, env={"PRIVATE": "secret-value"}, capture_output=True)

        identity = ("run-1", "02", "review", "1", "b"*40)
        for action in ("start", "ok"):
            result = command(action, self.db, *identity)
            self.assertEqual(result.returncode, 0, result.stderr)
        for extra in ("--token=secret-value", "raw dialogue"):
            rejected = command("start", self.db, *identity, extra)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertNotIn(extra.encode(), rejected.stderr)
        output = command("report", self.db, "run-1")
        self.assertEqual(output.stdout, b"")
        self.assertEqual(timing.report(self.db, "run-1")["events"][0]["result"], "ok")
        for sensitive in (b"secret-value", b"raw dialogue"):
            self.assertNotIn(sensitive, self.db.read_bytes() + output.stdout)
        self.assertNotEqual(command("start", self.db.parent, *identity).returncode, 0)
        self.assertEqual(command("report", self.db, "run-1").stdout, output.stdout)

    def test_run_windows(self):
        self.span("-", "specification", 0, 3)
        self.span("02", "implementation", 5, 8)
        self.span("-", "acceptance", 8, 10)
        self.span("-", "cleanup", 12, 14)
        result = timing.report(self.db, "run-1")
        self.assertEqual(result["spec_to_acceptance"], 10)
        self.assertEqual(result["ticket_to_acceptance"], 5)
        self.assertEqual(result["post_acceptance"], 4)

    def test_mixed_history_and_generic_replay(self):
        import sqlite3
        from contextlib import closing

        self.span("-", "clarification", 0, 1)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            for i, stage in enumerate(("to-spec", "to-tickets", "implement", "test", "validation")):
                conn.execute("INSERT INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                             ("run-1", "-", stage, 1, "a"*40, 102+i, 52+i, 103+i, "ok", None, None))
        for stage in ("to-spec", "to-tickets", "implement", "test", "validation"):
            with self.assertRaises(ValueError):
                self.event("start", 9, "-", stage)
        self.span("-", "implementation", 9, 12)
        self.span("-", "design", 7, 8)
        self.span("-", "acceptance", 12, 13)
        before = self.db.read_bytes()
        data = timing.report(self.db, "run-1")
        self.assertEqual(data["spec_to_acceptance"], 11)
        self.assertEqual(data["stages"]["implementation"], 1)
        self.assertEqual(data["stages"]["planning"], 1)
        self.assertEqual(data["stages"]["verification"], 1)
        self.assertEqual(data["stages"]["validation"], 1)
        self.assertEqual(data["events"][4]["original_stage"], "test")
        self.assertEqual(len(data["events"]), 8)
        self.assertEqual(self.db.read_bytes(), before)

    def create_old_database(self):
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("""CREATE TABLE spans (
                run TEXT, ticket TEXT, stage TEXT, attempt INTEGER, candidate TEXT,
                start REAL, clock REAL, finish REAL, result TEXT, resource TEXT, evidence TEXT,
                PRIMARY KEY(run,ticket,stage,attempt,candidate))""")

    def test_legacy_command_ids_are_not_retry_numbers(self):
        import sqlite3
        from contextlib import closing

        self.create_old_database()
        with closing(sqlite3.connect(self.db)) as conn, conn:
            for stage in ("dispatch", "validation", "delivery", "cleanup"):
                conn.execute("INSERT INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                             ("run-1", "01", stage, 1234567, "a"*40, 100, 50, 101, "ok", None, None))
        before = self.db.read_bytes()
        old = timing.report(self.db, "run-1")
        self.assertIsNone(old["retries"])
        self.assertEqual(old["stages"]["dispatch"], 1)
        self.assertEqual(self.db.read_bytes(), before)

        self.event("start", 2, "02", "dispatch", attempt=1234567)
        self.assertEqual(timing.report(self.db, "run-1")["retries"], 1)

    def test_old_database_ignores_reversed_intervals(self):
        import sqlite3
        from contextlib import closing

        self.create_old_database()
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         ("run-1", "01", "implement", 1, "a"*40, 5, 5, 2, "ok", None, None))
        before = self.db.read_bytes()
        old = timing.report(self.db, "run-1")
        self.assertEqual(self.db.read_bytes(), before)
        self.assertIsNone(old["workload"])
        self.assertEqual(old["incomplete"], 1)
        self.span("-", "acceptance", 6, 9)
        data = timing.report(self.db, "run-1")
        self.assertEqual(data["workload"], 3)
        self.assertIsNone(data["spec_to_acceptance"])
