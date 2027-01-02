import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from scripts.lib import improvement, timing


class Retention(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.db = self.project / "events.db"
        self.config = self.project / ".sdd/config.yaml"
        self.config.parent.mkdir()
        self.config.write_text("process_improvement: true")
        self.owner = improvement.scope(self.project, "demo", "spec-a")
        clock = patch("time.time", return_value=100)
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.event()

    def event(self, attempt=1, owner=None):
        owner = owner or self.owner
        timing.record(self.db, "start", owner.run, "01", "review", attempt,
                      "a"*40, owner=owner)

    def sql(self, statement):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            return conn.execute(statement).fetchall()

    def test_expiry_on_write_never_renews_replayed_keys(self):
        self.now.return_value = 2592099
        self.event(2)
        self.event()
        self.assertEqual(len(timing.report(self.db, self.owner.run)["events"]), 2)
        self.now.return_value += 1
        self.event()
        self.now.return_value += 1
        self.event()
        for table in ("spans", "span_context"):
            self.assertEqual(self.sql(f"SELECT attempt FROM {table}"), [(2,)])

    def snapshot(self, **kwargs):
        from scripts.lib.retention import snapshot
        return snapshot(self.db, self.project, self.owner, retro=True, **kwargs)

    def receipt(self):
        improvement.verified_result(self.db, self.owner.requirement(),
            dict(stage="delivery", result="completed", task="demo", sequence=1,
                 version="a"*40), confirmed_at=99)

    def test_snapshot_filters_by_collection_not_endpoint_and_requires_opt_in(self):
        self.receipt()
        self.now.return_value = 2592099
        self.event(2)
        self.assertEqual(self.snapshot().parent["outcome_at"], 99)
        self.now.return_value += 1
        self.config.write_text("process_improvement: false")
        with self.assertRaises(ValueError):
            self.snapshot()
        self.assertEqual(len(self.sql("SELECT * FROM spans")), 2)
        self.config.write_text("process_improvement: true")
        view = self.snapshot()
        self.assertTrue(view.expired)
        self.assertIsNone(view.parent["outcome"])
        self.assertEqual([e["attempt"] for e in view.events], [2])
        self.receipt()
        self.assertIsNone(self.snapshot().parent["outcome"])

    def save(self, view, success=True, **extra):
        from scripts.lib.retention import save_summary
        data = dict(version="v4", size=2, risk="low", dependencies=0, resources=1,
                    main_seconds=20, full_seconds=30, status="completed", gaps=[])
        return save_summary(self.db, self.project, view, data | extra,
                            retro=True, output_success=success)

    def test_success_only_and_retry_after_atomic_cleanup_failure(self):
        self.receipt()
        view = self.snapshot()
        for success in (False, None, "true"):
            self.assertIsNone(self.save(view, success))
        with self.assertRaises(ValueError):
            self.save(view, dialogue="private")
        self.assertIsNone(self.snapshot().summary)
        self.sql("""CREATE TRIGGER fail BEFORE DELETE ON spans
                 BEGIN SELECT RAISE(ABORT, 'locked'); END""")
        with self.assertRaises(sqlite3.Error):
            self.save(view)
        retry = self.snapshot()
        self.assertEqual(retry.summary["status"], "completed")
        self.assertEqual(len(retry.events), 1)
        self.sql("DROP TRIGGER fail")
        self.assertEqual(self.save(retry, size=3), retry.summary)
        self.assertEqual(self.snapshot().events, [])
        self.assertIsNone(self.snapshot().parent["outcome"])
        self.now.return_value += 2592001
        self.assertEqual(self.snapshot().summary, retry.summary)

    def test_direct_report_excludes_expired_without_maintenance(self):
        self.now.return_value += 2592000
        with self.assertRaises(ValueError):
            timing.report(self.db, self.owner.run)
        self.assertEqual(len(self.sql("SELECT * FROM spans")), 1)

    def test_wrong_project_and_unrequested_snapshot(self):
        from scripts.lib.retention import snapshot
        other = self.project / "other"
        (other / ".sdd").mkdir(parents=True)
        (other / ".sdd/config.yaml").write_text("process_improvement: true")
        for project, retro in ((other, True), (self.project, 1), (self.project, False)):
            with self.assertRaises(ValueError):
                snapshot(self.db, project, self.owner, retro=retro)

    def test_drift_before_save_or_during_commit_stops_cleanup(self):
        old = self.snapshot()
        self.event(2)
        with self.assertRaises(ValueError):
            self.save(old)
        self.assertIsNone(self.snapshot().summary)
        self.sql("""CREATE TRIGGER drift AFTER UPDATE OF summary ON improvement_runs
                 BEGIN UPDATE span_context SET phase='release' WHERE attempt=2; END""")
        with self.assertRaises(ValueError):
            self.save(self.snapshot())
        with self.assertRaises(ValueError):
            self.save(self.snapshot())
        self.assertEqual(len(self.snapshot().events), 2)

    def test_failed_write_or_bad_readback_preserves_pairs(self):
        for statement in ("SELECT RAISE(ABORT, 'fault')",
                          "UPDATE improvement_runs SET summary=NULL"):
            self.sql(f"""CREATE TRIGGER fault AFTER UPDATE OF summary ON improvement_runs
                      BEGIN {statement}; END""")
            with self.assertRaises((sqlite3.Error, ValueError)):
                self.save(self.snapshot())
            self.assertEqual(len(self.snapshot().events), 1)
            self.sql("DROP TRIGGER fault")

    def test_other_requirement_project_and_unowned_protected(self):
        foreign = improvement.scope(self.project / "foreign", "demo", "spec-a")
        self.event(owner=foreign)
        timing.record(self.db, "start", "legacy", "01", "review", 1, "a"*40)
        self.now.return_value += 2592000
        self.event(2)
        other = improvement.scope(self.project, "other", "spec-a")
        self.event(owner=other)
        self.save(self.snapshot())
        for table in ("spans", "span_context"):
            self.assertCountEqual(self.sql(f"SELECT run FROM {table}"),
                                  [(foreign.run,), ("legacy",), (other.run,)])

    def test_expired_progress_allows_new_receipt_but_not_replay(self):
        record = dict(stage="delivery", result="progress", task="demo",
                      sequence=1, version="a"*40)
        owner = self.owner.requirement()
        improvement.verified_result(self.db, owner, record, confirmed_at=None)
        self.now.return_value += 2592000
        improvement.verified_result(self.db, owner, record, confirmed_at=None)
        self.assertIsNone(self.snapshot().parent["outcome"])
        improvement.verified_result(self.db, owner, dict(record, sequence=2, result="completed"),
                                    confirmed_at=self.now.return_value)
        self.assertEqual(self.snapshot().parent["outcome"], "completed")

    def test_concurrent_writer_blocks_save_then_invalidates_input(self):
        view = self.snapshot()
        with closing(sqlite3.connect(self.db)) as writer, writer:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("INSERT INTO spans SELECT run,ticket,stage,2,candidate,start,clock,"
                           "finish,result,resource,evidence FROM spans")
            writer.execute("INSERT INTO span_context SELECT run,ticket,stage,2,candidate,"
                           "phase,clock_id,automatic FROM span_context")
            with self.assertRaises(sqlite3.OperationalError):
                self.save(view)
        with self.assertRaises(ValueError):
            self.save(view)
        self.assertEqual(len(self.snapshot().events), 2)

    def test_malformed_binding_and_unpaired_context_fail_closed(self):
        self.sql("UPDATE improvement_runs SET spec='spec-other' WHERE parent_run IS NOT NULL")
        self.now.return_value += 2592000
        self.event(owner=improvement.scope(self.project, "another", "spec-b"))
        self.assertEqual(len(self.sql("SELECT * FROM spans")), 2)
        self.sql("UPDATE improvement_runs SET spec='spec-a' WHERE spec='spec-other'")
        self.sql("UPDATE span_context SET attempt=3 WHERE attempt=1")
        with self.assertRaises(ValueError):
            self.snapshot()
        self.assertEqual(len(self.sql("SELECT * FROM spans")), 2)

    def test_partial_view_cannot_authorize_whole_requirement_cleanup(self):
        self.event(2)
        view = self.snapshot()
        view.events.pop()
        with self.assertRaises(ValueError):
            self.save(view)
        self.assertEqual(len(self.snapshot().events), 2)

    def test_same_ticket_in_two_specs_and_late_new_event(self):
        second = improvement.scope(self.project, "demo", "spec-b")
        self.event(owner=second)
        view = self.snapshot()
        self.assertEqual(len(view.events), 2)
        saved = self.save(view)
        self.assertEqual(self.snapshot().events, [])
        self.event(2, second)
        self.assertEqual(self.save(self.snapshot()), saved)
        self.assertEqual(len(self.snapshot().events), 1)
