import unittest

from agent.dev.testing import measurement


class MeasurementTests(unittest.TestCase):
    def test_parallel_retry_and_reuse(self):
        report = measurement.summary(10, 22, [
            ("execute", "a", 11, 16), ("execute", "b", 12, 15),
            ("retry", "b", 15, 18), ("reuse", "c", 18, 19)])
        self.assertEqual((12, 7, 11, None), tuple(
            report[key] for key in ("elapsed", "busy", "work", "wait")))
        self.assertEqual({"execute": (2, 5), "retry": (1, 3), "reuse": (1, 1)},
                         report["groups"])

    def test_bad_clock_warns_without_masking_failure(self):
        with self.assertLogs(level="WARNING"):
            self.assertIsNone(measurement.summary(0, 8, [("execute", "x", None, 5)]))
        self.assertEqual(4, measurement.summary(0, 8, [
            ("wait", "queue", 1, 4), ("wait", "lock", 2, 5)])["wait"])

    def test_diagnostic_keeps_real_result_and_exception(self):
        import subprocess
        import sys
        observed = []
        result = measurement.diagnose(observed.append, subprocess.run,
                                      [sys.executable, "-B", "-c", "exit(7)"])
        self.assertEqual(7, result.returncode)
        self.assertTrue(any("subprocess.py:run" in key for key in observed[0]))
        with self.assertLogs(level="WARNING"), self.assertRaises(ZeroDivisionError):
            measurement.diagnose(None, lambda: 1 / 0)

    def test_broken_warning_handler_preserves_business_outcome(self):
        import logging

        class BrokenHandler(logging.Handler):
            def emit(self, record):
                raise OSError("log unavailable")

        def fail():
            raise error

        logger = logging.getLogger()
        handler = BrokenHandler()
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        result = object()
        self.assertIs(result, measurement.diagnose(None, lambda: result))
        error = RuntimeError("business failure")
        with self.assertRaises(RuntimeError) as caught:
            measurement.diagnose(None, fail)
        self.assertIs(error, caught.exception)

    def test_existing_reports_preserve_identity_and_case_cost(self):
        report = {"results": [{"identity": "suite/a", "execution": {"label": "a"},
                               "details": {"outcome": "PASS", "processes": [
                                   {"timings": [{"id": "case", "duration_ms": 42}]}]}}]}
        data = measurement.collect(report, ["a\t0\tlog\t2\t5"], 1, 6,
                                   [("reuse", "suite/b", 1, 2)], {"jobs": 2})
        self.assertEqual(("execute", "suite/a", 2, 5), data["events"][-1])
        self.assertEqual([("suite/a", "case", 42)], data["slowest_ms"])
        self.assertEqual({"jobs": 2}, data["conditions"])
        with self.assertLogs(level="WARNING"):
            self.assertIsNone(measurement.collect(report, [], 1, 6, [], {}))

    def test_experiment_measures_real_repair_separately(self):
        from agent.dev.testing.measurement_experiment import gate_samples

        rows = list(gate_samples("on"))
        self.assertEqual(["first", "reuse", "repair"], [row["phase"] for row in rows])
        self.assertTrue(all(row["steps"] and row["seconds"] > 0 for row in rows))

    def test_failed_workload_never_becomes_a_sample(self):
        from agent.dev.testing.measurement_experiment import case_sample

        with self.assertRaises(AssertionError):
            case_sample("on", "install", "missing_workload.Example.test_missing")

    def test_install_and_reinstall_are_distinct_isolated_samples(self):
        from agent.dev.testing.measurement_experiment import install_samples

        rows = list(install_samples("on"))
        self.assertEqual(["install", "reinstall"], [row["phase"] for row in rows])
        for row in rows:
            self.assertTrue(any(":isolated_install:" in key for key in row["steps"]))

    def test_compare_requires_matched_alternating_rounds(self):
        conditions = dict(machine="a", tools="b", jobs=1, load="serial",
                          sample="suite.case", outcome="PASS", isolated=True)
        rows = [dict(mode=mode, seconds=value, conditions=conditions,
                     phase="first", temperature="cold")
                for mode, value in zip(["on", "off"] * 3, [1, 4, 2, 5, 3, 6])]
        self.assertEqual(2, measurement.compare(rows)["on"]["median"])
        warm = [dict(row, temperature="warm") for row in rows]
        self.assertEqual(5, measurement.compare(warm)["off"]["median"])
        for bad in (
                [row if row["mode"] == "on" else warm[i] for i, row in enumerate(rows)],
                rows[:-1] + [dict(rows[-1], phase="repair")],
                [dict(row, temperature=None) for row in rows],
                [dict(row, phase="") for row in rows],
                rows[:-2], rows[::-1][:1] + rows[1:], rows + [
                dict(rows[0], conditions=dict(conditions, sample="other")), rows[1]],
                [dict(row, conditions={}) for row in rows]):
            with self.assertLogs(level="WARNING"):
                self.assertIsNone(measurement.compare(bad))
