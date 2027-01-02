import tempfile
import unittest
from pathlib import Path

from scripts.lib import timing


class Events(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name).resolve() / "events.db"
        self.config = self.db.parent / ".sdd/config.yaml"
        self.config.parent.mkdir()
        self.config.write_text("process_improvement: true")

    def span(self, ticket, stage, start, end, attempt=1):
        for action, second in (("start", start), ("ok", end)):
            timing.record(self.db, action, "demo", ticket, stage, attempt, "a"*40,
                          wall=second, monotonic=second)

    def test_parallel_work_and_confirmed_wait(self):
        self.span("01", "implementation", 0, 10)
        self.span("02", "verification", 5, 15)
        self.span("-", "approval", 15, 20)
        self.span("02", "verification", 5, 15)
        data = timing.report(self.db, "demo")
        self.assertEqual(data["workload"], 20)
        self.assertEqual(data["wait"], 5)
        self.assertEqual(data["tickets"]["01"]["work"], 10)
        self.assertEqual((data["elapsed"], data["work"], data["approval"]), (20, 15, 5))
        self.assertEqual(data["peak_parallelism"], 2)
        self.assertEqual(data["tickets"]["02"]["stages"], {"verification": 10})
        self.assertEqual(data["counts"]["test"], 1)
        self.assertIsNone(data["critical_path"])

    def test_observed_counters_and_path_exclude_annotations_from_work(self):
        for name in ("agent-create", "agent-reuse", "reopen", "evidence-reuse", "critical"):
            self.span("01", name, 0, 12)
        self.span("01", "verification", 1, 3)
        self.span("01", "verification", 4, 6, 2)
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
                              cwd=self.db.parent, env=env, capture_output=True)

    def test_disabled_commands_never_load_timing(self):
        import subprocess
        import sys

        project = self.db.parent
        feature = project / ".sdd/spec-demo"
        feature.mkdir(parents=True)
        self.config.unlink()
        config = feature.parent / "config.yaml"
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="old")
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
from scripts.lib.cli import main
result = main(sys.argv[2:])
assert 'scripts.lib.timing' not in sys.modules
sys.exit(result)
"""
        for raw in (None, "{}", "process_improvement: false", "process_improvement: 1"):
            if raw:
                config.write_text(raw)
            for args in (("release", feature), ("timing", "start", self.db, "demo", "01",
                          "review", "1", "a"*40), ("timing", "summary", feature, "--full"),
                         ("timing", "report", self.db, "demo")):
                with self.subTest(config=raw, command=args[:2]):
                    result = subprocess.run([sys.executable, "-B", "-c", probe,
                                             Path(timing.__file__).parents[2], *args],
                                            cwd=project, env=env, capture_output=True)
                    self.assertNotIn(b"Traceback", result.stderr)
                    self.assertFalse(self.db.exists())
                    if raw == "process_improvement: 1":
                        self.assertIn(b"process_improvement", result.stdout + result.stderr)
                    elif args[0] == "timing":
                        self.assertEqual((result.stdout, result.stderr), (b"", b""))

    def test_disabled_project_preserves_dispatch_and_rejects_linked_config(self):
        import json
        project = self.db.parent
        feature = self.config.parent / "spec-demo"
        feature.mkdir()
        self.config.write_text("process_improvement: false")
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        result = self.cli("acquire", feature, "--workspace", project, "--run", "demo", **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        token = json.loads(result.stdout)["token"]
        result = self.cli("release", feature, SDD_TOKEN=token, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.db.exists())

        other = self.config.rename(project / "other.yaml")
        other.write_text("process_improvement: true")
        self.config.symlink_to(other)
        result = self.cli("timing", "start", self.db, "demo", "01", "review", "1", "a"*40, **env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("软链", result.stderr.decode())
        self.assertFalse(self.db.exists())

    def test_acquire_never_inherits_parent_opt_in(self):
        parent = self.db.parent
        for child, root, ref in (("other", ".sdd", "other/.sdd/sub/../spec-demo"),
                                 ("b", "custom", "spec-demo"),
                                 ("linked", ".sdd", "alias/spec-demo")):
            with self.subTest(child=child):
                project = parent / child
                (project / ".sdd").mkdir(parents=True)
                (project / ".sdd/config.yaml").write_text("process_improvement: false")
                folder = project / root
                (folder / "spec-demo").mkdir(parents=True)
                (folder / "sub").mkdir()
                if child == "linked":
                    (parent / "alias").symlink_to(folder)
                flags = ["--root", "b/custom"] if child == "b" else []
                db = project / "events.db"
                result = self.cli("acquire", ref, *flags, "--workspace", child, "--run", "demo",
                                  SDD_TIMING_DB=str(db), SDD_TIMING_RUN="demo")
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertFalse(db.exists())

    def test_unknown_or_conflicting_project_skips_collection(self):
        project = self.db.parent
        (project / "custom/spec-demo").mkdir(parents=True)
        (project / ".sdd/spec-demo").mkdir()
        (project / "other").mkdir()
        (project / "alias").symlink_to(project / ".sdd")
        cases = (
            ("release", "custom/spec-demo"),
            ("acquire", "spec-demo", "--workspace", "other", "--run", "demo"),
            ("release", "spec-demo", "--root", "missing"),
            ("release", "alias/spec-demo"),
        )
        for index, args in enumerate(cases):
            with self.subTest(args=args):
                db = project / f"unknown-{index}.db"
                self.cli(*args, SDD_TIMING_DB=str(db), SDD_TIMING_RUN="demo")
                self.assertFalse(db.exists())

    def test_custom_root_uses_explicit_child_workspace(self):
        project = self.db.parent / "child"
        (project / "custom/spec-demo").mkdir(parents=True)
        (project / ".sdd").mkdir()
        (project / ".sdd/config.yaml").write_text("process_improvement: true")
        self.config.write_text("process_improvement: false")
        result = self.cli("acquire", "spec-demo", "--root", "child/custom",
                          "--workspace", "child", "--run", "demo",
                          SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(self.db.exists())

    def test_direct_queries_cannot_read_existing_events(self):
        (self.config.parent / "spec-demo").mkdir()
        self.span("01", "review", 0, 5)
        before = self.db.read_bytes()
        for enabled in ("true", "false"):
            self.config.write_text("process_improvement: " + enabled)
            for query in (("report", self.db, "demo"), ("summary", "spec-demo", "--full")):
                with self.subTest(enabled=enabled, query=query):
                    result = self.cli("timing", *query, SDD_TIMING_DB=str(self.db),
                                      SDD_TIMING_RUN="demo", SDD_RETRO="true")
                    self.assertEqual(result.stdout, b"")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.db.read_bytes(), before)

    def test_retro_cannot_borrow_another_projects_opt_in(self):
        self.span("01", "review", 0, 5)
        other = self.db.parent / "other/.sdd/spec-demo"
        other.mkdir(parents=True)
        result = self.retro("summary", other, "--full", SDD_TIMING_DB=str(self.db),
                            SDD_TIMING_RUN="demo")
        self.assertEqual(result.stdout.decode().strip(), "项目未开启过程改进")

    def test_explicit_retro_only_explains_disabled_project(self):
        self.config.write_text("process_improvement: false")
        result = self.retro("summary", "spec-demo", "--full", SDD_TIMING_DB=str(self.db))
        self.assertEqual(result.stdout.decode().strip(), "项目未开启过程改进")
        self.assertEqual(result.stderr, b"")
        self.assertFalse(self.db.exists())

    def retro(self, *args, **env):
        import subprocess
        import sys
        code = """
import sys
sys.path.insert(0, sys.argv[1])
from scripts.lib.cli import main
sys.exit(main(sys.argv[2:], retro=True))
"""
        return subprocess.run([sys.executable, "-B", "-c", code, Path(timing.__file__).parents[2],
                               "timing", *args], cwd=self.db.parent, env=env, capture_output=True)

    def test_unified_handoff_is_compatible(self):
        import json
        identity = ("demo", "01", "review", "1", "a"*40)
        for action in ("start", "ok", "ok"):
            result = self.cli("timing", action, self.db, *identity)
            self.assertEqual(result.returncode, 0, result.stderr)
        before = self.db.stat().st_mtime_ns
        report = self.retro("report", self.db, "demo")
        self.assertEqual(json.loads(report.stdout), timing.report(self.db, "demo"))
        self.assertEqual(self.db.stat().st_mtime_ns, before)
        bad = self.cli("timing", "start", self.db, *identity, "--private=secret")
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"secret", bad.stderr)
        self.assertEqual(self.retro("report", self.db, "missing").returncode, 1)

    def test_real_commands_preserve_failure_and_skip_queries(self):
        feature = self.config.parent / "spec-demo"
        feature.mkdir()
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="retry")
        for name in ("check", "status", "session", "archive"):
            self.cli(name, feature, **env)
        self.assertFalse(self.db.exists())
        for args in (("archive", feature, "--apply"), ("baseline", feature, "01",
                     "--workspace", self.db.parent, "--evidence", "missing"), ("release", feature)):
            result = self.cli(*args, **env)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.cli(*args, **env)
        events = timing.report(self.db, "demo")["events"]
        self.assertEqual(sorted(row["stage"] for row in events), ["delivery", "dispatch", "verification"])
        self.assertIsNone(timing.report(self.db, "demo")["counts"]["rerun"])
        self.assertTrue(all(row["result"] == "failed" for row in events))
        env["SDD_TIMING_DB"] = str(feature)
        failed = self.cli(*args, **env)
        self.assertEqual((failed.returncode, failed.stdout), (1, result.stdout))
        self.assertIn(b"Timing unavailable", failed.stderr)

    def test_default_task_context_and_basic_summary(self):
        feature = self.config.parent / "spec-demo"
        feature.mkdir()
        self.cli("release", feature, XDG_CACHE_HOME=str(self.db.parent))
        db = self.db.parent / "sdd" / "timing.db"
        basic = timing.summary(db, timing.task_run(feature))
        self.assertEqual(set(basic), {"elapsed", "work", "approval", "unknown", "incomplete", "costs", "wait", "workload"})
        self.assertEqual(basic["incomplete"], 0)
        self.assertIsNone(timing.summary(feature, "demo"))

    def test_success_with_unavailable_log_and_readonly_task_summary(self):
        import json
        feature = self.config.parent / "spec-demo"
        feature.mkdir()
        env = dict(XDG_CACHE_HOME=str(self.db.parent))
        self.cli("release", feature, **env)
        result = self.retro("summary", feature, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["incomplete"], 0)
        result = self.cli("acquire", feature, "--workspace", self.db.parent, "--run", "demo",
                          SDD_TIMING_DB=str(feature))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["ok"])
        self.assertIn(b"Timing unavailable", result.stderr)

    def test_short_revision_and_qualified_ticket_keep_dispatch_event(self):
        feature = self.config.parent / "spec-demo"
        feature.mkdir()
        self.cli("claim", feature, "spec-demo#01", "--base", "abc", "--worker", "w",
                 "--mtime-ns", "1", "--sha256", "a"*64,
                 SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        event, = timing.report(self.db, "demo")["events"]
        self.assertEqual((event["ticket"], event["candidate"]), ("01", "0"*40))

    def test_cost_groups_and_clock_boundaries(self):
        for phase, attempt, start, finish in (("initial", 1, 0, 4), ("recheck", 2, 6, 9),
                                              ("release", 3, 8, 12)):
            for action, second in (("start", start), ("ok", finish)):
                timing.record(self.db, action, "demo", "01", "verification", attempt,
                              "a"*40, wall=second, monotonic=second, phase=phase)
        basic = timing.summary(self.db, "demo")
        self.assertEqual(basic["work"], 10)
        self.assertEqual([basic["costs"][phase]["work"]
                          for phase in ("initial", "recheck", "release")], [4, 3, 4])
        details = timing.report(self.db, "demo")["costs"]["recheck"]
        self.assertEqual(details["tickets"]["01"]["counts"]["rerun"], 1)
        self.assertIsNone(details["wait"])
        timing.record(self.db, "start", "demo", "02", "review", 1, "a"*40,
                      wall=0, monotonic=0, clock_id="another")
        mixed = timing.report(self.db, "demo")
        self.assertIsNone(mixed["work"])
        self.assertIsNone(mixed["elapsed"])
        self.assertEqual(mixed["incomplete"], 1)
        self.assertIsNone(mixed["tickets"]["02"]["work"])

    def test_optional_project_report_preserves_timing(self):
        import json
        self.span("01", "review", 0, 5)
        (self.config.parent / "spec-demo").mkdir()
        source = self.db.parent / "report.json"
        slow = {"id": "case-1", "duration_ms": 320}
        source.write_text(json.dumps({"results": [{"details": {"slowest": [slow]}}],
                                      "verification": {"errors": ["missing receipt"]}}))
        args = ("summary", "spec-demo", "--full", "--project-report", source)
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        result = self.retro(*args, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["diagnostics"],
                         {"slowest": [slow], "invalidation": ["missing receipt"]})
        source.write_text("broken")
        data = json.loads(self.retro(*args, **env).stdout)
        self.assertEqual(data["work"], 5)
        self.assertIsNone(data["diagnostics"]["invalidation"])

    def test_interrupted_retry_and_missing_start_keep_phase(self):
        for action, attempt, second in (("start", 1, 0), ("interrupted", 1, 2),
                                        ("start", 2, 4), ("ok", 2, 7), ("ok", 3, 8)):
            timing.record(self.db, action, "demo", "01", "implementation", attempt,
                          "a"*40, wall=second, monotonic=second, phase="initial")
        group = timing.report(self.db, "demo")["costs"]["initial"]
        self.assertEqual(group["incomplete"], 1)
        self.assertEqual(group["retries"], 1)
        self.assertEqual(group["work"], 5)
        self.assertEqual(group["unknown"], 3)
