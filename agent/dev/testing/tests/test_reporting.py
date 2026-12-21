"""报告适配层的公开 CLI 契约：用例计数、脱敏与旧机器接口。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "reporting.py"


class ReportingContract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.batch = self.base / "batch"
        self.work = self.base / "work"
        self.batch.mkdir()
        self.work.mkdir()
        (self.batch / "results.tsv").write_text("suite\texit_code\tlog\n")
        (self.work / "plan").write_text("manual skill:demo:manual\n")

    def publish(self, log, code=0, env=None):
        path = self.work / "suite.log"
        path.write_text(log)
        (self.work / "status.tsv").write_text(f"manual\t{code}\t{path}\t1\t1\n")
        result = subprocess.run([sys.executable, "-B", str(CLI), str(self.batch), str(self.work)],
                                capture_output=True, text=True, env={**os.environ, **(env or {})})
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads((self.batch / "report.json").read_text())

    def test_independent_unittest_counts_sum_to_suite_total(self):
        report = self.publish("Ran 2 tests in 0.1s\nOK\nRan 3 tests in 0.2s\nOK\n")
        row, = report["results"]
        self.assertTrue(report["complete"])
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["details"]["cases"], 5)
        self.assertEqual(row["details"]["exit_code"], 0)
        self.assertIn("manual\t0\tsuite.1", (self.batch / "results.tsv").read_text())

    def test_aggregate_total_is_the_independent_cases_source(self):
        report = self.publish("Ran 2 tests in 0.1s\n总计: 5, 通过: 5, 失败: 0\nRan 3 tests in 0.2s\n")
        self.assertEqual(report["results"][0]["details"]["cases"], 5)

    def test_credential_fields_are_redacted_but_plain_cookie_diagnosis_survives(self):
        report = self.publish(
            "cookie 校验失败：用 --cookie 复核\n"
            "Authorization: Bearer private-example-static\n"
            "Cookie: session=private-cookie\n"
            "Set-Cookie: session=private-set-cookie; Path=/; HttpOnly\n"
            "private-example-env\n",
            code=7, env={"DEMO_TOKEN": "private-example-env"},
        )
        text = (self.batch / "suite.1").read_text()
        self.assertIn("cookie 校验失败：用 --cookie 复核", text)
        self.assertNotIn("cookie [REDACTED]", text)
        for secret in ("private-example-static", "private-cookie", "private-set-cookie",
                       "private-example-env", "${DEMO_TOKEN}"):
            self.assertNotIn(secret, text)
        row, = report["results"]
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(row["details"]["exit_code"], 7)
        self.assertIn("manual\t7\tsuite.1", (self.batch / "results.tsv").read_text())


if __name__ == "__main__":
    unittest.main()
