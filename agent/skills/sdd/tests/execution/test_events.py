import tempfile
import time
import unittest
from pathlib import Path

from scripts.lib import timing
from scripts.lib.improvement import scope


class Events(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.epoch = int(time.time()) - 60
        self.db = Path(directory.name).resolve() / "events.db"
        self.config = self.db.parent / ".sdd/config.yaml"
        self.config.parent.mkdir()
        self.config.write_text("process_improvement: true")

    def span(self, ticket, stage, start, end, attempt=1):
        for action, second in (("start", start), ("ok", end)):
            timing.record(self.db, action, "demo", ticket, stage, attempt, "a"*40,
                          wall=self.epoch + second, monotonic=second)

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

    def cli(self, *args, stdin=None, **env):
        import subprocess
        import sys
        env.setdefault("XDG_CACHE_HOME", str(self.db.parent))
        return subprocess.run([sys.executable, "-B", Path(timing.__file__).parents[1] / "sdd.py", *args],
                              cwd=self.db.parent, env=env, input=stdin, capture_output=True)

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

    def test_non_combined_or_blocked_requests_do_not_load_statistics(self):
        import subprocess
        import sys

        probe = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts.lib import retro

def run(request, action="handoff", available=True):
    result = retro.run(Path.cwd(), "missing.db", "demo", request=request, action=action,
                       task="demo", available=available, output=None, analyze=None)
    assert not any("scripts.lib." + module in sys.modules for module in
                   ("delivery_metrics", "history", "retention", "timing"))
    return result

assert run("/retro") is None
assert run("/sdd") is None
if sys.argv[2] == "true":
    assert run("/sdd /retro", None) is None
    assert run("/sdd /retro", available=False) == "缺少 retro 入口。"
else:
    assert run("/sdd /retro") == "未开启过程改进。"
"""
        for enabled in ("true", "false"):
            self.config.write_text("process_improvement: " + enabled)
            result = subprocess.run([sys.executable, "-B", "-c", probe,
                                     Path(timing.__file__).parents[2], enabled],
                                    cwd=self.db.parent, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_resume_requires_matching_completion_before_reading_events(self):
        import json
        import subprocess
        import sys

        data = dict(stage="delivery", result="declined", version="a"*40,
                    dependencies={}, basis=["verified"], body="done")
        result = self.cli("evidence-append", "--workspace", self.db.parent, "--new", "demo",
                          stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db),
                          SDD_TIMING_RUN="demo")
        task = json.loads(result.stdout)["task"]
        probe = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts.lib import retro
retro.run(Path.cwd(), "events.db", "demo", request="/sdd /retro", action="resume",
          task=sys.argv[2], available=True, output=None, analyze=None)
assert "scripts.lib.retention" not in sys.modules
"""
        check = subprocess.run([sys.executable, "-B", "-c", probe,
                                Path(timing.__file__).parents[2], task],
                               cwd=self.db.parent, capture_output=True)
        self.assertEqual(check.returncode, 0, check.stderr)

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
        env.setdefault("XDG_CACHE_HOME", str(self.db.parent))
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
        child = scope(self.db.parent, "demo", feature.name).run
        events = timing.report(self.db, child)["events"]
        self.assertEqual(sorted(row["stage"] for row in events), ["delivery", "dispatch", "verification"])
        self.assertIsNone(timing.report(self.db, child)["counts"]["rerun"])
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
        basic = timing.summary(db, scope(self.db.parent, timing.task_run(feature), feature.name).run)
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
        event, = timing.report(self.db, scope(self.db.parent, "demo", feature.name).run)["events"]
        self.assertEqual((event["ticket"], event["candidate"]), ("01", "0"*40))

    def test_cost_groups_and_clock_boundaries(self):
        for phase, attempt, start, finish in (("initial", 1, 0, 4), ("recheck", 2, 6, 9),
                                              ("release", 3, 8, 12)):
            for action, second in (("start", start), ("ok", finish)):
                timing.record(self.db, action, "demo", "01", "verification", attempt,
                              "a"*40, wall=self.epoch + second, monotonic=second, phase=phase)
        basic = timing.summary(self.db, "demo")
        self.assertEqual(basic["work"], 10)
        self.assertEqual([basic["costs"][phase]["work"]
                          for phase in ("initial", "recheck", "release")], [4, 3, 4])
        details = timing.report(self.db, "demo")["costs"]["recheck"]
        self.assertEqual(details["tickets"]["01"]["counts"]["rerun"], 1)
        self.assertIsNone(details["wait"])
        timing.record(self.db, "start", "demo", "02", "review", 1, "a"*40,
                      wall=self.epoch, monotonic=0, clock_id="another")
        mixed = timing.report(self.db, "demo")
        self.assertIsNone(mixed["work"])
        self.assertIsNone(mixed["elapsed"])
        self.assertEqual(mixed["incomplete"], 1)
        self.assertIsNone(mixed["tickets"]["02"]["work"])

    def test_optional_project_report_preserves_timing(self):
        import json
        owner = scope(self.db.parent, "demo", "spec-demo")
        for action, second in (("start", 0), ("ok", 5)):
            timing.record(self.db, action, owner.run, "01", "review", 1, "a"*40,
                          owner=owner, wall=self.epoch + second, monotonic=second)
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
                          "a"*40, wall=self.epoch + second, monotonic=second, phase="initial")
        group = timing.report(self.db, "demo")["costs"]["initial"]
        self.assertEqual(group["incomplete"], 1)
        self.assertEqual(group["retries"], 1)
        self.assertEqual(group["work"], 5)
        self.assertEqual(group["unknown"], 3)

    def test_scoped_retries(self):
        import sqlite3
        self.span("01", "review", 0, 5)
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="retry")
        for name in ("spec-a", "spec-b", "spec-a"):
            feature = self.config.parent / name
            feature.mkdir(exist_ok=True)
            self.cli("claim", feature, "01", "--base", "a"*40, "--worker", "w",
                     "--mtime-ns", "1", "--sha256", "a"*64, **env)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM spans WHERE stage='dispatch'").fetchone(), (2,))
            rows = db.execute("""SELECT spec, ticket, parent_run FROM improvement_runs
                JOIN spans USING(run) WHERE summary IS NULL ORDER BY spec""").fetchall()
            self.assertEqual([row[:2] for row in rows], [("spec-a", "01"), ("spec-b", "01")])
            self.assertEqual(rows[0][2], rows[1][2])
            self.assertEqual(db.execute("SELECT count(*) FROM improvement_runs WHERE run=?",
                                        (rows[0][2],)).fetchone(), (1,))

    def test_milestones_and_supplement(self):
        import sqlite3
        for marker in ("run-start", "consensus-confirmed"):
            for attempt in ("1", "2"):
                result = self.cli("timing", "start", self.db, "demo", "-", marker, attempt, "a"*40)
                self.assertEqual(result.returncode, 0, result.stderr)
        for action in ("start", "ok"):
            result = self.cli("timing", action, self.db, "demo", "01", "rework", "1",
                              "a"*40, "--spec", "spec-a", "--resource", "omission")
            self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(self.db) as db:
            rows = db.execute("""SELECT stage, start=finish FROM spans JOIN improvement_runs USING(run)
                                 WHERE parent_run IS NULL ORDER BY start""").fetchall()
            self.assertEqual(rows, [("run-start", 1), ("consensus-confirmed", 1)])
            self.assertEqual(db.execute("""SELECT spec,resource,result FROM spans
                JOIN improvement_runs USING(run) WHERE ticket='01'""").fetchall(),
                [("spec-a", "omission", "ok")])

    def test_delivery_receipt(self):
        import json
        import sqlite3
        for outcome in ("completed", "terminated"):
            env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN=outcome, SDD_TIMING_CLOCK="host")
            target = ("--new", "demo")
            first = None
            for status in ("declined", "pending", "progress", outcome, outcome):
                data = dict(stage="delivery", version="a"*40, dependencies={}, result=status,
                            basis=["private-text"], body="private-text")
                before = time.time()
                result = self.cli("evidence-append", "--workspace", self.db.parent, *target,
                                  stdin=json.dumps(data).encode(), **env)
                self.assertEqual(result.returncode, 0, result.stdout)
                target = ("--task", json.loads(result.stdout)["task"])
                with sqlite3.connect(self.db) as db:
                    row = db.execute("""SELECT outcome,outcome_at,outcome_clock,summary
                        FROM improvement_runs WHERE run=?""", (scope(self.db.parent, outcome).run,)).fetchone()
                self.assertEqual(row, (status, row[1], "host", None))
                if status in ("declined", "pending", "progress"):
                    self.assertIsNone(row[1])
                elif first is None:
                    self.assertTrue(before <= row[1] <= time.time())
                    first = row[1]
                else:
                    self.assertEqual(row[1], first)
            self.assertNotIn(b"private-text", self.db.read_bytes())

    def test_resume_and_explicit_history_from_actual_receipts(self):
        import json
        from scripts.lib import retro

        project = self.db.parent
        owners = []
        calls = []

        def output(data):
            calls.append(data)
            return True

        for status in ("failed", "interrupted", "terminated", "completed"):
            data = dict(stage="delivery", result=status, version="a"*40,
                        dependencies={}, basis=["verified"], body="done")
            result = self.cli("evidence-append", "--workspace", project, "--new", "demo",
                              stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db),
                              SDD_TIMING_RUN=status)
            self.assertEqual(result.returncode, 0, result.stdout)
            receipt = json.loads(result.stdout)
            owners.append(scope(project, status))
            args = dict(request="/sdd /retro", task=receipt["task"], available=True,
                        action="resume", output=output, analyze=lambda: True)
            retro.run(project, self.db, status, **args)
            self.assertEqual(len(calls), int(status == "completed"))
        self.assertEqual(calls[0]["deliveries"], 1)
        absent = scope(project, "absent")
        owners.extend([absent, owners[0]])
        for details in (False, True):
            retro.run(project, self.db, "completed", **args, history=True, details=details,
                      owners=owners, versions=("a"*40, "b"*40))
            history = calls[-1]
            self.assertEqual(history["summaries"], 1)
            self.assertIn(absent.parent, history["missing"])
            if not details:
                self.assertEqual(history["raw"], {})
        self.assertEqual(history["detail_statuses"], dict(failed=1, interrupted=1, terminated=1))
        self.assertTrue(all(row["deliveries"] == 0 for row in history["raw"].values()))
        self.assertFalse(history["tracks"]["unknown"]["comparable"])

    def test_version_reliability_includes_only_verified_live_receipts_per_sample(self):
        import json
        from scripts.lib import retro

        project = self.db.parent
        old, new = "a"*40, "b"*40
        owners, samples, calls = [], {}, []

        def output(data):
            calls.append(data)
            return True

        cases = [(old, "completed", "real")]*10 + [(new, "completed", "real")]*7
        cases += [(new, status, "real") for status in ("failed", "interrupted", "terminated")]
        cases += [(new, "failed", "isolated"), (new, "failed", None), ("v1", "failed", "real")]
        for index, (version, status, sample) in enumerate(cases):
            alias = f"run-{index}"
            data = dict(stage="delivery", result=status, version=version,
                        dependencies={}, basis=["verified"], body="done")
            result = self.cli("evidence-append", "--workspace", project, "--new", "demo",
                              stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db),
                              SDD_TIMING_RUN=alias)
            self.assertEqual(result.returncode, 0, result.stdout)
            owner = scope(project, alias)
            owners.append(owner)
            if sample:
                samples[owner.parent] = sample
            if status == "completed":
                args = dict(request="/sdd /retro", task=json.loads(result.stdout)["task"],
                            available=True, action="resume", output=output, analyze=lambda: True)
                if index != 16:
                    retro.run(project, self.db, alias, **args, labels=dict(sample=sample))
        self.assertEqual(len(calls), 16)
        current = owners[16]
        # Only the coordinator's in-memory summary carries this sample label.
        del samples[current.parent]
        options = dict(history=True, versions=(old, new), sample_by_parent=samples,
                       labels=dict(sample="real"))
        for selected, details, expected in ((owners[:16], False, 6), (owners, False, 7),
                                             (owners + [current], True, 10)):
            retro.run(project, self.db, "run-16", **dict(args, analyze=lambda: False),
                      **options, owners=selected, details=details)
            comparison = calls[-1]
            group = comparison["tracks"]["real"]["groups"][new]
            self.assertEqual(group["total"], expected)
            self.assertNotIn(current.parent, comparison["details"])
            self.assertNotIn(current.parent, comparison["missing"])
            if not details:
                self.assertEqual(comparison["raw"], {})
        mapped = dict(options, labels={}, sample_by_parent={**samples, current.parent: "real"})
        retro.run(project, self.db, "run-16", **dict(args, analyze=lambda: False),
                  **mapped, details=True, owners=owners)
        self.assertEqual(calls[-1]["tracks"]["real"]["groups"][new]["success_rate"], .7)
        retro.run(project, self.db, "run-16", **args, **mapped, details=True, owners=owners)
        self.assertEqual(calls[-1]["tracks"]["real"]["groups"][new]["success_rate"], .7)
        retro.run(project, self.db, "run-16", **args, **options, details=True, owners=owners)
        history = calls[-1]
        self.assertEqual(history["summaries"], 17)
        pair = history["tracks"]["real"]
        self.assertEqual(pair["groups"][old]["total"], 10)
        group = pair["groups"][new]
        self.assertEqual((group["total"], group["success_rate"]), (10, .7))
        self.assertEqual(group["statuses"], dict(completed=7, failed=1, interrupted=1, terminated=1))
        self.assertFalse(pair["comparable"])
        self.assertFalse(pair["faster"])
        for sample in ("isolated", "unknown"):
            self.assertEqual(history["tracks"][sample]["groups"][new]["statuses"], {"failed": 1})

    def test_selected_completed_receipts_count_before_first_retro(self):
        import json
        from scripts.lib import history

        project = self.db.parent
        version = "b"*40
        owners = []
        for index, status in enumerate(["completed"]*7 + ["failed", "interrupted", "terminated"]):
            alias = f"raw-{index}"
            data = dict(stage="delivery", result=status, version=version,
                        dependencies={}, basis=["verified"], body="done")
            result = self.cli("evidence-append", "--workspace", project, "--new", "demo",
                              stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db),
                              SDD_TIMING_RUN=alias)
            self.assertEqual(result.returncode, 0, result.stdout)
            owners.append(scope(project, alias))
        options = dict(versions=("a"*40, version), history=True,
                       sample_by_parent={owner.parent: "real" for owner in owners})
        before = self.db.read_bytes()
        self.assertEqual(history.compare(self.db, project, owners, retro=True, **options)["raw"], {})
        result = history.compare(self.db, project, owners, retro=True, details=True, **options)
        group = result["tracks"]["real"]["groups"][version]
        self.assertEqual((group["total"], group["success_rate"]), (10, .7))
        self.assertEqual(result["summaries"], 0)
        self.assertEqual(self.db.read_bytes(), before)

    def test_first_receipt_without_run_override(self):
        import json
        import sqlite3
        data = dict(stage="delivery", version="a"*40, dependencies={}, result="completed",
                    basis=["verified"], body="done")
        result = self.cli("evidence-append", "--workspace", self.db.parent, "--new", "demo",
                          stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stderr, b"")
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT outcome FROM improvement_runs").fetchall(),
                             [("completed",)])

    def test_historical_collision(self):
        import sqlite3
        child = scope(self.db.parent, "demo", "spec-a").run
        timing.record(self.db, "start", child, "01", "review", 1, "a"*40)
        feature = self.config.parent / "spec-a"
        feature.mkdir()
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        result = self.cli("release", feature, **env)
        self.assertIn(b"Timing unavailable", result.stderr)
        result = self.cli("timing", "ok", self.db, child, "01", "review", "1", "a"*40)
        self.assertNotEqual(result.returncode, 0)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT result FROM spans").fetchall(), [(None,)])

    def test_resume_child_and_cross_project(self):
        import sqlite3
        for project in (self.db.parent, self.db.parent / "other"):
            feature = project / ".sdd/spec-a"
            feature.mkdir(parents=True)
            (feature.parent / "config.yaml").write_text("process_improvement: true")
            env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="same")
            self.cli("release", feature, **env)
            env["SDD_TIMING_RUN"] = scope(project, "demo", "spec-a").run
            self.cli("release", feature, **env)
        bad = self.cli("timing", "start", self.db, "demo", "01", "review", "1", "a"*40)
        self.assertNotEqual(bad.returncode, 0)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("""SELECT count(*),count(DISTINCT project)
                FROM spans JOIN improvement_runs USING(run)""").fetchone(), (2, 2))

    def test_unowned_child_never_used_for_scoped_summary(self):
        feature = self.config.parent / "spec-a"
        feature.mkdir()
        old = scope(self.db.parent, "demo", "spec-a").run
        timing.record(self.db, "start", old, "01", "review", 1, "a"*40)
        self.cli("timing", "start", self.db, "demo", "-", "run-start", "1", "0"*40)
        result = self.retro("summary", feature, "--full", SDD_TIMING_DB=str(self.db),
                            SDD_TIMING_RUN="demo")
        self.assertEqual(result.stdout, b"")

    def test_child_delivery_returns_to_parent(self):
        import json
        import sqlite3
        feature = self.config.parent / "spec-a"
        feature.mkdir()
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        self.cli("release", feature, **env)
        child = scope(self.db.parent, "demo", feature.name)
        env["SDD_TIMING_RUN"] = child.run
        data = dict(stage="delivery", result="completed", version="v1",
                    dependencies={}, basis=["verified"], body="done")
        result = self.cli("evidence-append", "--workspace", self.db.parent, "--new", "demo",
                          stdin=json.dumps(data).encode(), **env)
        self.assertEqual(result.returncode, 0, result.stdout)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT run FROM improvement_runs WHERE outcome='completed'"
                                        " AND outcome_at IS NOT NULL").fetchall(), [(child.parent,)])
            self.assertEqual(db.execute("SELECT run FROM spans WHERE stage='verification'").fetchall(),
                             [(child.parent,)])

    def test_replaying_completed_task_under_another_alias_cannot_duplicate_success(self):
        import json
        import sqlite3
        from scripts.lib import retro

        project = self.db.parent
        data = dict(stage="delivery", result="completed", version="a"*40,
                    dependencies={}, basis=["verified"], body="done")

        def append(alias, *target):
            result = self.cli("evidence-append", "--workspace", project, *target,
                              stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db),
                              SDD_TIMING_RUN=alias)
            self.assertEqual(result.returncode, 0, result.stdout)
            return json.loads(result.stdout)["task"]

        task = append("original", "--new", "demo")
        outputs = []

        def resume(alias):
            def output(data):
                outputs.append((alias, data["status"]))
                return True

            retro.run(project, self.db, alias, request="/sdd /retro", action="resume",
                      task=task, available=True, output=output, analyze=lambda: True)

        for alias in ("before", "original", "after"):
            if alias != "original":
                self.assertEqual(append(alias, "--task", task), task)
            resume(alias)
        with sqlite3.connect(self.db) as db:
            saved = db.execute("SELECT run FROM improvement_runs WHERE summary IS NOT NULL")
            self.assertEqual(saved.fetchall(), [(scope(project, "original").parent,)])
        self.assertEqual(outputs, [("original", "completed")])

    def test_resume_refuses_ambiguous_legacy_task_bindings(self):
        import json
        import sqlite3
        from scripts.lib import retro

        project = self.db.parent
        data = dict(stage="delivery", result="completed", version="a"*40,
                    dependencies={}, basis=["verified"], body="done")
        for alias in ("one", "two"):
            result = self.cli("evidence-append", "--workspace", project, "--new", "demo",
                              stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(self.db),
                              SDD_TIMING_RUN=alias)
            self.assertEqual(result.returncode, 0, result.stdout)
        task = json.loads(result.stdout)["task"]
        # Reproduce a database collected before cross-alias binding checks.
        with sqlite3.connect(self.db) as db:
            db.execute("""UPDATE improvement_runs SET outcome_task=(
                SELECT outcome_task FROM improvement_runs WHERE run=?)""",
                (scope(project, "two").parent,))
        outputs = []
        retro.run(project, self.db, "two", request="/sdd /retro", action="resume",
                  task=task, available=True, output=outputs.append, analyze=lambda: True)
        self.assertEqual(outputs, [])

    def test_retry_after_missed_terminal_has_no_endpoint(self):
        import json
        import sqlite3
        for status in ("completed", "terminated"):
            target = ("--new", "demo")
            for db in (self.db.parent, self.db):
                data = dict(stage="delivery", result=status, version="v1",
                            dependencies={}, basis=["verified"], body="done")
                result = self.cli("evidence-append", "--workspace", self.db.parent, *target,
                                  stdin=json.dumps(data).encode(), SDD_TIMING_DB=str(db),
                                  SDD_TIMING_RUN=status)
                self.assertEqual(result.returncode, 0, result.stdout)
                if db == self.db.parent:
                    self.assertIn(b"Timing unavailable", result.stderr)
                target = ("--task", json.loads(result.stdout)["task"])
            with sqlite3.connect(self.db) as db:
                self.assertEqual(db.execute("SELECT outcome,outcome_at FROM improvement_runs WHERE run=?",
                    (scope(self.db.parent, status).run,)).fetchone(), (status, None))

    def test_baseline_registered_worktree_only(self):
        import json
        import sqlite3
        import subprocess
        from .test_ownership import Ownership, version

        project = self.db.parent / "repo"
        project.mkdir()
        self.feature = project / ".sdd/spec-a"
        (self.feature / "issues").mkdir(parents=True)
        (self.feature / "spec.md").write_text("# Spec")
        config = self.feature.parent / "config.yaml"
        config.write_text("process_improvement: true")
        ticket = Ownership.ticket(self)
        (self.feature / "evidence").mkdir()
        (self.feature / "evidence/base.txt").write_text("verified")
        work = self.db.parent / "worker"

        def git(*args):
            return subprocess.check_output(["git", "-C", project, *args], text=True).strip()

        git("init", "-q", "-b", "main")
        git("add", "-f", ".sdd/config.yaml")
        git("-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "--no-gpg-sign", "-qm", "base")
        git("worktree", "add", "-qb", "task", work)
        env = dict(SDD_TIMING_DB=str(self.db), SDD_TIMING_RUN="demo")
        result = self.cli("acquire", self.feature, "--workspace", project, "--run", "r", **env)
        env["SDD_TOKEN"] = json.loads(result.stdout)["token"]
        result = self.cli("claim", self.feature, "01", "--worker", "w", "--branch", "task",
                          "--base", git("rev-parse", "HEAD"), *version(ticket), **env)
        self.assertEqual(result.returncode, 0, result.stdout)

        def baseline(folder):
            return self.cli("baseline", self.feature, "01", "--workspace", folder,
                            "--evidence", "evidence/base.txt", **env)

        other = self.db.parent / "other"
        git("init", "-q", other)
        baseline(other)
        nested = work / "nested"
        nested.mkdir()
        baseline(nested)
        result = baseline(work)
        self.assertEqual(result.returncode, 0, result.stdout)
        config.write_text("process_improvement: false")
        baseline(work)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT run,ticket,result FROM spans WHERE stage='verification'"
                                        ).fetchall(), [(scope(project, "demo", "spec-a").run, "01", "ok")])
