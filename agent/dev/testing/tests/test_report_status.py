"""公开报告入口保留旧状态，并在 details 中给出诊断类别。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "reporting.py"


class ReportStatusContract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.batch = self.base / "batch"
        self.work = self.base / "work"
        self.batch.mkdir()
        self.work.mkdir()
        (self.batch / "results.tsv").write_text("suite\texit_code\tlog\n")

    def report(self, entries):
        plan, status = [], []
        for label, code, text in entries:
            path = self.work / f"{label}.log"
            path.write_text(text)
            plan.append(f"{label} id/{label}")
            if code is not None:
                status.append(f"{label}\t{code}\t{path}\t1\t1")
        (self.work / "plan").write_text("\n".join(plan) + "\n")
        (self.work / "status.tsv").write_text("\n".join(status) + "\n")
        result = subprocess.run([sys.executable, "-B", str(CLI), str(self.batch), str(self.work)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads((self.batch / "report.json").read_text())

    def test_skip_error_and_failure_categories_are_observable(self):
        report = self.report([
            ("skipped", 0, "[SKIP] 需要 Bash 5+\n"),
            ("broken", 77, "[ERROR] executor failed\n"),
            ("failed", 3, "FAILED (failures=2)\n"),
            ("passed", 0, "OK\n"),
            ("missing", None, ""),
        ])
        self.assertFalse(report["complete"])
        self.assertEqual(report["status_counts"],
                         {"PASS": 1, "FAIL": 1, "ERROR": 1, "SKIP": 1, "NOT_RUN": 1})
        rows = {row["details"]["label"]: row for row in report["results"]}
        self.assertEqual(rows["skipped"]["status"], "PASS")
        self.assertEqual(rows["skipped"]["details"]["outcome"], "SKIP")
        self.assertEqual(rows["broken"]["status"], "FAIL")
        self.assertEqual(rows["broken"]["details"]["outcome"], "ERROR")
        self.assertIn("executor failed", " ".join(rows["broken"]["diagnostics"]))
        self.assertEqual(rows["failed"]["details"]["failure_category"], "assertion")
        self.assertEqual(rows["passed"]["details"]["outcome"], "PASS")
        self.assertEqual(rows["missing"]["details"]["outcome"], "NOT_RUN")
        self.assertIn("failed\t3\t", (self.batch / "results.tsv").read_text())
