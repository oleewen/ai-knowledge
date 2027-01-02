import sqlite3
import tempfile
from contextlib import closing
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.lib import improvement, retention, timing


class History(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        self.db = self.project / "events.db"
        self.config = self.project / ".sdd/config.yaml"
        self.config.parent.mkdir()
        self.config.write_text("process_improvement: true")
        self.owners = []
        clock = patch("time.time", return_value=100)
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def add(self, version=None, **changes):
        owner = improvement.scope(self.project, f"task-{len(self.owners)}", "spec-a")
        self.owners.append(owner)
        timing.record(self.db, "start", owner.run, "01", "review", 1, "a"*40, owner=owner)
        if version:
            view = retention.snapshot(self.db, self.project, owner, retro=True)
            data = dict(version=version, size=2, risk="low", dependencies=0, resources=1,
                        coverage="all", environment="mac", scope="fixed", sample="real",
                        main_seconds=80, full_seconds=100, status="completed", gaps=[],
                        recoveries=0)
            retention.save_summary(self.db, self.project, view, data | changes,
                                   retro=True, output_success=True)
        return owner

    def compare(self, versions=("old", "new"), **flags):
        from scripts.lib.history import compare
        return compare(self.db, self.project, self.owners, versions=versions,
                       **({"retro": True, "history": True} | flags))

    def test_conflicting_legacy_receipts_are_missing_even_if_only_one_is_selected(self):
        first, second, third = self.add("old"), self.add("old"), self.add("new")
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE improvement_runs SET outcome_task=? WHERE run IN (?,?)",
                         ("a"*64, first.parent, second.parent))
        before = self.db.read_bytes()
        for selected in ([first, second], [second]):
            self.owners = [*selected, third]
            result = self.compare(details=True)
            self.assertEqual(result["summaries"], 1)
            self.assertEqual(result["missing"], [owner.parent for owner in selected])
            self.assertEqual(result["raw"], {})
            self.assertEqual(list(result["tracks"]["real"]["groups"]), ["new"])
            self.assertEqual(self.db.read_bytes(), before)

    def test_explicit_only_project_bound_summary_first(self):
        saved = self.add("old")
        self.owners.extend([saved.requirement(), improvement.scope(self.project, "absent"),
                            improvement.scope(self.project / "other", "foreign")])
        with self.assertRaises(ValueError):
            self.compare(history=1)
        with self.assertRaises(ValueError):
            self.compare(retro=False)
        result = self.compare(details=True)
        self.assertEqual(result["summaries"], 1)
        self.assertEqual(result["details"], [])
        self.assertEqual(result["missing"], [self.owners[2].parent])
        self.assertIn("reviewed-only", result["bias"])
        self.config.write_text("process_improvement: false")
        with self.assertRaises(ValueError):
            self.compare()

    def test_only_requested_live_details_can_fill_a_gap(self):
        old = self.add()
        self.now.return_value += 1
        live = self.add()
        improvement.verified_result(self.db, live.requirement(),
            dict(stage="delivery", result="failed", task="task-1", sequence=1,
                 version="a"*40), confirmed_at=None)
        self.now.return_value = 2592100
        self.assertEqual(self.compare()["missing"], [old.parent, live.parent])
        result = self.compare(details=True)
        self.assertEqual(result["expired"], [old.parent])
        self.assertEqual(result["details"], [live.parent])
        self.assertEqual(result["raw"][live.parent]["status"], "failed")
        self.assertIn("ungrouped-details", result["bias"])

    def test_recent_failure_counts_even_when_the_run_started_31_days_ago(self):
        version = "b"*40
        long_run = self.add()
        self.now.return_value += 31*86400
        improvement.verified_result(self.db, long_run.requirement(),
            dict(stage="delivery", result="failed", task="long", sequence=1,
                 version=version), confirmed_at=None)
        for status in ["completed"]*7 + ["failed", "interrupted", "terminated"]:
            self.add(version, status=status)
        options = dict(versions=("a"*40, version), sample_by_parent={long_run.parent: "real"})
        self.assertEqual(self.compare(**options)["missing"], [long_run.parent])
        result = self.compare(**options, details=True)
        self.assertIn(long_run.parent, result["expired"])
        group = result["tracks"]["real"]["groups"][version]
        self.assertEqual((group["total"], group["success_rate"]), (11, 7/11))
        self.now.return_value += 30*86400
        self.assertEqual(self.compare(**options, details=True)["missing"], [long_run.parent])

    def test_unmaintained_expiry_is_read_only_and_scoped(self):
        selected = self.add()
        self.add()
        self.owners = [selected]
        self.now.return_value = 2592099
        self.assertEqual(self.compare()["expired"], [])
        self.now.return_value += 1
        result = self.compare()
        self.assertEqual(result["expired"], [selected.parent])
        self.assertEqual(result["raw"], {})
        self.assertEqual(self.compare(details=True)["expired"], [selected.parent])
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM spans").fetchone(), (2,))

    def test_faster_successes_do_not_hide_reliability_loss(self):
        for _ in range(10):
            self.add("old")
        for i in range(7):
            self.add("new", main_seconds=56, full_seconds=70, recoveries=int(i == 0))
        for status in ("failed", "terminated", "interrupted"):
            self.add("new", status=status)
        self.owners.append(self.owners[-1])
        pair = self.compare()["tracks"]["real"]
        new = pair["groups"]["new"]
        self.assertEqual(new["total"], 10)
        self.assertEqual(new["success_rate"], .7)
        self.assertEqual(new["recoveries"], 1)
        self.assertEqual(new["statuses"], dict(completed=7, failed=1, interrupted=1, terminated=1))
        self.assertEqual(pair["median_delta"]["full_seconds"], -30)
        self.assertIn("reliability", pair["investigate"])
        self.assertFalse(pair["faster"])

    def test_full_window_regression_and_experiments_are_separate(self):
        for duration in (100, 110, 120):
            self.add("old", full_seconds=duration)
            self.add("new", main_seconds=60, full_seconds=duration + 10)
            self.add("old", sample="isolated")
            self.add("new", sample="isolated", main_seconds=50, full_seconds=70)
        tracks = self.compare()["tracks"]
        pair = tracks["real"]
        self.assertTrue(pair["comparable"])
        self.assertEqual(pair["groups"]["new"]["times"]["full_seconds"],
                         dict(n=3, median=120, spread=20, worst=130))
        self.assertIn("full_seconds", pair["investigate"])
        self.assertFalse(pair["faster"])
        self.assertTrue(tracks["isolated"]["faster"])

    def test_mismatched_or_incomplete_groups_are_observations_only(self):
        self.add("old")
        self.add("new", size=3, risk="high", dependencies=1, coverage=None, scope="added",
                 resources=2, environment="linux", full_seconds=90)
        self.add("other", sample="isolated")
        self.add("old", sample="partial")
        self.add("new", sample="partial", full_seconds=None)
        tracks = self.compare()["tracks"]
        for pair in tracks.values():
            self.assertFalse(pair["comparable"])
            self.assertFalse(pair["median_delta"])
        self.assertCountEqual(tracks["real"]["mismatch"],
                              "size risk dependencies coverage scope resources environment".split())
        self.assertIn("version", tracks["isolated"]["mismatch"])
        self.assertIn("full_seconds", tracks["partial"]["mismatch"])

    def test_known_expiry_is_visible_even_without_loading_details(self):
        old = self.add()
        self.now.return_value += 2592000
        self.add("old", gaps=["expired"], full_seconds=None)
        result = self.compare()
        self.assertEqual(result["expired"], [old.parent, self.owners[1].parent])
        self.assertEqual(result["details"], [])

    def test_unknown_version_cannot_turn_100_to_70_into_a_speedup(self):
        self.add("unknown", full_seconds=100)
        self.add("new", main_seconds=56, full_seconds=70)
        pair = self.compare(("unknown", "new"))["tracks"]["real"]
        self.assertFalse(pair["faster"])
        self.assertFalse(pair["comparable"])
        self.assertIn("version", pair["mismatch"])
        self.assertEqual(pair["median_delta"], {})

    def test_unknown_recovery_count_is_not_zero(self):
        self.add("old", recoveries=None)
        group = self.compare()["tracks"]["real"]["groups"]["old"]
        self.assertIsNone(group["recoveries"])

    def test_retries_are_separate_from_recoveries_and_unknown_is_preserved(self):
        self.add("old", retries=2, recoveries=1)
        self.add("old", retries=3, recoveries=0, status="failed")
        self.owners.append(self.owners[-1].requirement())
        self.add("new", retries=0)
        self.add("new")
        groups = self.compare()["tracks"]["real"]["groups"]
        self.assertEqual(groups["old"]["retries"], 5)
        self.assertEqual(groups["old"]["recoveries"], 1)
        self.assertIsNone(groups["new"]["retries"])

    def test_unknown_collection_times_do_not_infer_expiry_or_block_other_samples(self):
        bad = self.add()
        live = self.add()
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE improvement_runs SET collected_at='unknown' WHERE run IN (?,?)",
                         (bad.parent, bad.run))
        for details in (False, True):
            result = self.compare(details=details)
            self.assertEqual(result["expiry_unknown"], [bad.parent])
            self.assertEqual(result["expired"], [])
            self.assertEqual(result["details"], [live.parent] if details else [])

    def test_identical_missing_features_cannot_establish_comparability(self):
        self.add("old", risk=None, environment="UNKNOWN")
        self.add("new", risk=None, environment="UNKNOWN", main_seconds=56, full_seconds=70)
        pair = self.compare()["tracks"]["real"]
        self.assertCountEqual(pair["mismatch"], ["risk", "environment"])
        self.assertFalse(pair["faster"])

    def test_unpaired_events_cannot_produce_a_partial_history(self):
        bad = self.add()
        timing.record(self.db, "start", bad.run, "01", "review", 2, "a"*40, owner=bad)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("DELETE FROM span_context WHERE run=? AND attempt=2", (bad.run,))
        result = self.compare(details=True)
        self.assertEqual(result["missing"], [bad.parent])
        self.assertEqual(result["raw"], {})
