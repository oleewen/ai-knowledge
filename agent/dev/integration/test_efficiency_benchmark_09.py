"""Synthetic CLI fixtures only. No pilot is executed."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


def report(rows):
    script = Path(__file__).with_name("efficiency_benchmark_09.py")
    result = subprocess.run([sys.executable, script], text=True, capture_output=True,
                            input=json.dumps(rows) if rows else "", check=True)
    return json.loads(result.stdout)


class BenchmarkTest(unittest.TestCase):
    def test_empty(self):
        result = report([])
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["performance"], "未验证")
        self.assertEqual(result["functional"], "未验证")

    def runs(self):
        return [dict(run=str(i), evidence=f"fixture-{i}", kind="real", scale="15 tickets",
                     hardware="test", concurrency=3, cache="cold", version="v1",
                     coverage="full+integration", first_s=i * 10000,
                     release_s=i * 10000 + duration, wait_s=30, spec_s=5, cleanup_s=6,
                     authorized=True, protected=True, prior_verified=True,
                     coverage_ok=True, independent=True, explained=True, passed=True)
                for i, duration in enumerate((6000, 4800, 5400))]

    def test_median_includes_wait_only_within_execution(self):
        rows = self.runs()
        result = report(rows)
        self.assertEqual(result["runs"][0], dict(rows[0], elapsed_s=6000))
        self.assertEqual((result["median_s"], result["slowest_s"]), (5400, 6000))
        self.assertEqual(result["performance"], "达标")
        rows[2]["release_s"] += 1
        self.assertEqual(report(rows)["performance"], "未达标")
        self.assertEqual(report(rows[:2])["performance"], "未验证")

    def test_reject_invalid_batch_without_selecting_favorable_subset(self):
        for change in (dict(run="0"), dict(evidence="fixture-0"), dict(kind="replay"),
                       dict(scale="small"), dict(cache="warm"), dict(hardware=""),
                       dict(concurrency=True), dict(version="v2"), dict(coverage="partial"),
                       dict(wait_s=-1), dict(first_s=30000)):
            with self.subTest(change=change):
                rows = self.runs()
                rows[2].update(change)
                result = report(rows)
                self.assertEqual(result["performance"], "未验证")
                self.assertTrue(result["errors"])
                self.assertEqual(result["count"], 0)

    def test_quality_stops_even_with_replay_or_fast_median(self):
        for key in ("authorized", "protected", "prior_verified", "coverage_ok",
                    "independent", "explained", "passed"):
            rows = self.runs()
            rows[2][key] = False
            result = report(rows)
            self.assertEqual(result["functional"], "未通过")
            self.assertEqual(result["decision"], "停止推广")
            self.assertIn(key, str(result["errors"]))
            rows[0]["kind"] = "replay"
            self.assertEqual(report(rows)["decision"], "停止推广")
        self.assertEqual(report(self.runs())["decision"], "待复核")

    def test_missing_proof_and_unknown_stage_times(self):
        rows = self.runs()
        del rows[0]["spec_s"]
        self.assertIsNone(report(rows)["runs"][0]["spec_s"])
        del rows[0]["independent"]
        result = report(rows)
        self.assertEqual(result["decision"], "待验")
        self.assertEqual(len(result["input_sha256"]), 64)
