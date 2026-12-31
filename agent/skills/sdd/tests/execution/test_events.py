import tempfile
import unittest
from pathlib import Path

from scripts.lib import timing


class Events(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "events.db"

    def span(self, ticket, stage, start, end, attempt=1):
        for action, second in (("start", start), ("ok", end)):
            timing.record(self.db, action, "demo", ticket, stage, attempt, "a"*40,
                          wall=second, monotonic=second)

    def test_parallel_work_and_confirmed_wait(self):
        self.span("01", "implement", 0, 10)
        self.span("02", "test", 5, 15)
        self.span("-", "approval", 15, 20)
        self.span("02", "test", 5, 15)
        data = timing.report(self.db, "demo")
        self.assertEqual((data["elapsed"], data["work"], data["approval"]), (20, 15, 5))
        self.assertEqual(data["peak_parallelism"], 2)
        self.assertEqual(data["tickets"]["02"]["stages"], {"test": 10})
        self.assertEqual(data["counts"]["test"], 1)
        self.assertIsNone(data["critical_path"])

    def test_observed_counters_and_path_exclude_annotations_from_work(self):
        for name in ("agent-create", "agent-reuse", "reopen", "evidence-reuse", "critical"):
            self.span("01", name, 0, 12)
        self.span("01", "test", 1, 3)
        self.span("01", "test", 4, 6, 2)
        self.span("01", "rework", 6, 7)
        report = timing.report(self.db, "demo")
        self.assertEqual(report["critical_path"], 12)
        self.assertEqual(report["work"], 5)
        self.assertEqual(report["unknown"], 7)
        self.assertEqual(report["tickets"]["01"]["counts"], {
            "agent-create": 1, "agent-reuse": 1, "reopen": 1, "evidence-reuse": 1,
            "test": 2, "rerun": 1, "rework": 1})

    def cli(self, *args, **env):
        import subprocess
        import sys
        return subprocess.run([sys.executable, "-B", Path(timing.__file__).parents[1] / "sdd.py", *args],
                              env=env, capture_output=True)

    def test_unified_handoff_is_compatible(self):
        import json
        identity = ("demo", "01", "review", "1", "a"*40)
        for action in ("start", "ok", "ok"):
            result = self.cli("timing", action, self.db, *identity)
            self.assertEqual(result.returncode, 0, result.stderr)
        before = self.db.stat().st_mtime_ns
        report = self.cli("timing", "report", self.db, "demo")
        self.assertEqual(json.loads(report.stdout), timing.report(self.db, "demo"))
        self.assertEqual(self.db.stat().st_mtime_ns, before)
        bad = self.cli("timing", "start", self.db, *identity, "--private=secret")
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"secret", bad.stderr)
        self.assertEqual(self.cli("timing", "report", self.db, "missing").returncode, 1)

    def test_real_commands_preserve_failure_and_skip_queries(self):
        feature = self.db.parent / "spec-demo"
        feature.mkdir()
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="retry")
        for name in ("check", "status", "session", "archive"):
            self.cli(name, feature, **env)
        self.assertFalse(self.db.exists())
        for args in (("archive", feature, "--apply"), ("baseline", feature, "01",
                     "--workspace", feature, "--evidence", "missing"), ("release", feature)):
            result = self.cli(*args, **env)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.cli(*args, **env)
        events = timing.report(self.db, "demo")["events"]
        self.assertEqual(sorted(row["stage"] for row in events), ["delivery", "dispatch", "validation"])
        self.assertTrue(all(row["result"] == "failed" for row in events))
        env["SDD_TIMING_DB"] = str(feature)
        failed = self.cli(*args, **env)
        self.assertEqual((failed.returncode, failed.stdout), (1, result.stdout))
        self.assertIn(b"Timing unavailable", failed.stderr)

    def test_default_task_context_and_basic_summary(self):
        feature = self.db.parent / "spec-demo"
        feature.mkdir()
        self.cli("release", feature, XDG_CACHE_HOME=str(self.db.parent))
        db = self.db.parent / "sdd" / "timing.db"
        basic = timing.summary(db, timing.task_run(feature))
        self.assertEqual(set(basic), {"elapsed", "work", "approval", "unknown", "incomplete"})
        self.assertEqual(basic["incomplete"], 0)
        self.assertIsNone(timing.summary(feature, "demo"))

    def test_success_with_unavailable_log_and_readonly_task_summary(self):
        import json
        feature = self.db.parent / "spec-demo"
        feature.mkdir()
        env = dict(XDG_CACHE_HOME=str(self.db.parent))
        self.cli("release", feature, **env)
        result = self.cli("timing", "summary", feature, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["incomplete"], 0)
        result = self.cli("acquire", feature, "--workspace", self.db.parent, "--run", "demo",
                          SDD_TIMING_DB=str(feature))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["ok"])
        self.assertIn(b"Timing unavailable", result.stderr)

    def test_short_revision_and_qualified_ticket_keep_dispatch_event(self):
        feature = self.db.parent / "spec-demo"
        feature.mkdir()
        self.cli("claim", feature, "spec-demo#01", "--base", "abc", "--worker", "w",
                 "--mtime-ns", "1", "--sha256", "a"*64,
                 SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        event, = timing.report(self.db, "demo")["events"]
        self.assertEqual((event["ticket"], event["candidate"]), ("01", "0"*40))
