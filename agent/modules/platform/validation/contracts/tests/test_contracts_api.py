"""Contracts tests: statuses, necessity/execution separation, exit-code mapping."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.validation import contracts as c  # noqa: E402


class ContractsApiTests(unittest.TestCase):
    def test_check_result_rejects_unknown_states(self):
        with self.assertRaises(ValueError):
            c.CheckResult("x", "PASSED")
        with self.assertRaises(ValueError):
            c.CheckResult("x", "PASS", necessity="maybe")
        with self.assertRaises(ValueError):
            c.CheckResult("x", "PASS", execution="running")

    def test_result_keeps_separate_fields(self):
        item = c.CheckResult("structure", "UNVERIFIED", "a.md", "来源不可读",
                             necessity="optional", execution="not_run",
                             diagnostics=(c.Diagnostic("E1", "msg"),))
        payload = item.to_dict()
        self.assertEqual(payload["status"], "UNVERIFIED")
        self.assertEqual(payload["necessity"], "optional")
        self.assertEqual(payload["execution"], "not_run")
        self.assertEqual(payload["diagnostics"][0]["code"], "E1")

    def test_exit_code_mapping(self):
        self.assertEqual(c.aggregate_exit_code([{"status": "PASS"}]), 0)
        self.assertEqual(c.aggregate_exit_code([{"status": "PASS"}, {"status": "UNVERIFIED"}]), 2)
        self.assertEqual(c.aggregate_exit_code([{"status": "FAIL"}, {"status": "UNVERIFIED"}]), 1)
        self.assertEqual(c.aggregate_exit_code([{"status": "NOT_RUN"}]), 2)

    def test_registration_identity(self):
        reg = c.CheckerRegistration("platform/validation/engine", "structure", "api")
        self.assertEqual(reg.identity, "platform/validation/engine#structure")


if __name__ == "__main__":
    unittest.main()
