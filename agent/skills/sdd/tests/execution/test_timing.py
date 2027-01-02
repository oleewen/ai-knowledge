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


class DeliveryWindows(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        self.feature = self.project / ".sdd/spec-a"
        self.feature.mkdir(parents=True)
        (self.feature.parent / "config.yaml").write_text("process_improvement: true")
        self.db = self.project / "events.db"
        self.alias = "demo"
        clock = patch("time.time", return_value=10000)
        clock.start()
        self.addCleanup(clock.stop)

    def span(self, stage, start, end=None, spec=None, attempt=1, **kwargs):
        from scripts.lib import improvement
        owner = improvement.scope(self.project, self.alias, spec)
        for action, minute in (("start", start), ("ok", end)):
            if minute is not None:
                timing.record(self.db, action, owner.run, "01" if spec else "-", stage,
                              attempt, "a"*40, wall=minute*60, monotonic=minute*60,
                              owner=owner, **kwargs)

    def receipt(self, minute, result="completed", sequence=1, clock=None):
        from scripts.lib import improvement
        owner = improvement.scope(self.project, self.alias)
        improvement.verified_result(self.db, owner,
            dict(stage="delivery", result=result, task=self.alias, sequence=sequence,
                 version="a"*40), confirmed_at=None if minute is None else minute*60,
            clock_id=clock)

    def delivery(self, *, overview=False):
        import json
        import os
        from contextlib import redirect_stdout
        from io import StringIO
        from scripts.lib import cli

        with patch.dict(os.environ, SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN=self.alias), \
                patch.object(Path, "cwd", return_value=self.project), redirect_stdout(StringIO()) as out:
            self.assertEqual(cli.main(["timing", "summary", str(self.feature), "--full"],
                                      retro=True), 0)
        report = json.loads(out.getvalue())
        return report if overview else report["delivery"]

    def test_critical_duration_requires_evidence_in_overview_windows_and_tickets(self):
        self.span("run-start", 0)
        self.span("consensus-confirmed", 1)
        self.span("review", 2, 8, "spec-a")
        self.span("critical", 2, 8, "spec-a")
        self.receipt(10)
        report = self.delivery(overview=True)
        data = report["delivery"]
        for detail in (report, data["specs"]["spec-a"]):
            self.assertIsNone(detail["critical_path"])
            self.assertIsNone(detail["tickets"]["01"]["critical_path"])
        for window in ("full", "main"):
            self.assertIsNone(data[window + "_critical_path_seconds"])

    def test_only_proven_exclusive_wait_outside_parallel_work_is_deducted(self):
        self.span("run-start", 0)
        self.span("consensus-confirmed", 20)
        self.span("consensus-confirmed", 25)
        self.span("approval", 30, 60, resource="user-exclusive", evidence="wait.md")
        self.span("review", 50, 55, "spec-a")
        self.span("implementation", 52, 60, "spec-b")
        self.span("approval", 70, 80, attempt=2)
        self.receipt(140)
        data = self.delivery()
        for key, natural, net in (("main", 120, 100), ("full", 140, 120)):
            self.assertEqual(data[key + "_seconds"], natural*60)
            self.assertEqual(data[key + "_deducted_seconds"], 1200)
            self.assertEqual(data[key + "_net_seconds"], net*60)

    def test_resumed_changes_need_evidence_and_keep_original_start(self):
        self.span("run-start", 0)
        self.span("consensus-confirmed", 1)
        self.span("implementation", 1, 2, "spec-a")
        self.receipt(2, "interrupted")
        self.span("run-start", 10, attempt=2)
        for i, reason in enumerate(("addition", "omission", "deviation", "addition")):
            self.span("rework", 10+i, 11+i, "spec-a", attempt=i+1, resource=reason,
                      evidence="change.md" if i < 3 else None)
        self.receipt(14, sequence=2)
        data = self.delivery()
        self.assertEqual((data["full_seconds"], data["main_unknown_seconds"]), (840, 480))
        self.assertEqual(data["changes"], dict(addition=1, omission=1, deviation=1,
                                               unknown=1, rework=2))

    def test_combined_output_then_analysis_then_retention(self):
        from scripts.lib import retro, retention, improvement

        self.span("run-start", 0)
        self.span("consensus-confirmed", 1)
        self.span("review", 1, 5, "spec-a")
        self.receipt(6, "declined")
        owner = improvement.scope(self.project, self.alias)

        def view():
            return retention.snapshot(self.db, self.project, owner, retro=True)

        calls = []
        def output(data):
            calls.append(data)
            return True

        def analyze():
            calls.append("analysis")
            return success

        def run(action="handoff", **kwargs):
            return retro.run(self.project, self.db, self.alias, request="/sdd /retro",
                             action=action, task=self.alias, available=True,
                             output=output, analyze=analyze, **kwargs)

        success = False
        run()
        self.assertEqual(calls, [])
        self.receipt(6, sequence=2)
        run()
        self.assertEqual(calls[0]["full_seconds"], 360)
        self.assertEqual(calls[1:], ["analysis"])
        self.assertTrue(view().events)
        self.assertIsNone(view().summary)
        success = True
        run("resume")
        self.assertEqual(view().events, [])
        self.assertEqual(view().summary["main_seconds"], 300)
        run("resume")
        self.assertEqual(calls[-2]["full_seconds"], 360)
        self.assertIn("summary-only", calls[-2]["gaps"])

    def test_history_requires_explicit_selection_and_only_reads_selected_runs(self):
        from scripts.lib import retro, improvement

        self.span("run-start", 0)
        self.receipt(6)
        calls = []
        def output(data):
            calls.append(data)
            return True

        args = dict(request="/sdd /retro", action="handoff", task=self.alias, available=True,
                    output=output, analyze=lambda: True,
                    owners=[improvement.scope(self.project, "other")], versions=("v1", "v2"))
        retro.run(self.project, self.db, self.alias, **args)
        self.assertEqual(len(calls), 1)
        retro.run(self.project, self.db, self.alias, **args, history=True)
        self.assertEqual(calls[2]["missing"], [args["owners"][0].parent])
        self.assertEqual(calls[2]["summaries"], 0)

    def test_joint_work_and_same_ticket_drilldown_per_requirement(self):
        for alias in ("demo", "independent"):
            self.alias = alias
            self.span("run-start", 0)
            self.span("consensus-confirmed", 0)
            self.span("implementation", 0, 60, "spec-a")
            self.span("review", 20, 100, "spec-b")
            self.span("verification", 60, 105, "spec-c", attempt=2)
            self.receipt(100, "pending")
            pending = self.delivery()
            self.assertEqual(pending["deliveries"], 0)
            self.assertIsNone(pending["main_seconds"])
            self.receipt(100, sequence=2)
            data = self.delivery()
            self.assertEqual(data["deliveries"], 1)
            self.assertEqual(data["main_seconds"], 6000)
            self.assertEqual(data["main_work_seconds"], 6000)
            for spec, minutes in zip(("spec-a", "spec-b", "spec-c"), (60, 80, 40)):
                detail = data["specs"][spec]
                self.assertEqual(detail["work"], minutes*60)
                self.assertEqual(detail["tickets"]["01"]["work"], minutes*60)
            self.assertEqual(data["specs"]["spec-c"]["counts"]["rerun"], 1)

    def test_gaps_critical_annotations_and_competing_waits(self):
        self.span("run-start", 0)
        self.span("consensus-confirmed", 10)
        proof = dict(resource="user-exclusive", evidence="approval.md")
        self.span("approval", 0, 30, **proof)
        self.span("approval", 20, 40, "spec-a", **proof)
        self.span("resource", 15, 22, "spec-b")
        self.span("dependency", 20, 25, "spec-c")
        self.span("approval", 25, 27, "spec-d", resource="user-exclusive")
        self.span("review", 28, 30, "spec-a")
        self.span("rework", 30, 32, "spec-a")
        self.span("critical", 28, 32, "spec-a", evidence="path.md")
        self.span("critical", 24, 33, "spec-a", attempt=2)
        self.span("verification", 32, 35, "spec-a", attempt=2)
        self.span("implementation", 37, spec="spec-e")
        self.receipt(50)
        data = self.delivery()
        # Exclusive pieces [10,15), [27,28), [35,37). Missing finish blocks from 37.
        self.assertEqual(data["main_deducted_seconds"], 8*60)
        self.assertEqual(data["full_deducted_seconds"], 18*60)
        self.assertEqual(data["main_critical_path_seconds"], 4*60)
        self.assertEqual(data["specs"]["spec-a"]["tickets"]["01"]["critical_path"], 4*60)
        self.assertEqual(data["main_unknown_seconds"], 13*60)
        self.assertEqual(data["specs"]["spec-e"]["incomplete"], 1)
        self.assertIn("incomplete", data["gaps"])
        self.assertIsNone(data["specs"]["spec-b"]["critical_path"])

    def test_incomparable_clocks_expiry_and_missing_boundaries(self):
        for case in ("foreign-child", "foreign-end", "no-start", "no-end", "expired",
                     "terminated", "foreign-start", "no-consensus"):
            with self.subTest(case=case):
                self.alias = case
                if case != "no-start":
                    self.span("run-start", 0, clock_id="other" if case == "foreign-start" else None)
                if case != "no-consensus":
                    self.span("consensus-confirmed", 2)
                self.span("review", 2, 6, "spec-a")
                self.span("critical", 2, 6, "spec-a")
                self.span("verification", 6, 8, "spec-b",
                          clock_id="other" if case == "foreign-child" else None)
                self.receipt(None if case == "no-end" else 10,
                             "terminated" if case == "terminated" else "completed",
                             clock="other" if case == "foreign-end" else None)
                with patch("time.time", return_value=2592001 if case == "expired" else 10000):
                    data = self.delivery()
                self.assertTrue(data["gaps"])
                self.assertEqual(data["main_seconds"], 480 if case in ("no-start", "foreign-start") else None)
                self.assertEqual(data["full_seconds"], 600 if case == "no-consensus" else None)
                if case != "no-consensus":
                    for field in ("net", "work", "critical_path", "unknown"):
                        self.assertIsNone(data["full_" + field + "_seconds"])

    def test_unbounded_prefix_cannot_erase_known_work_or_prove_a_critical_path(self):
        self.span("run-start", 0)
        self.span("consensus-confirmed", 2)
        self.span("review", None, 6, "spec-a")
        self.span("implementation", 1, 4, "spec-b")
        self.span("approval", 3, 9, resource="user-exclusive", evidence="wait.md")
        self.receipt(10)
        data = self.delivery()
        self.assertEqual(data["main_deducted_seconds"], 180)
        self.assertEqual(data["main_unknown_seconds"], 180)
        self.assertIsNone(data["main_critical_path_seconds"])
        self.assertIsNone(data["specs"]["spec-a"]["work"])
