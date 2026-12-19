"""Public Testing validate and coverage APIs."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from modules.sdx.testing import TestingError, coverage_scope, validate


class TestingApiTests(unittest.TestCase):
    def test_validate_missing_file_fails_closed(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "TDD-CASE.md"
            with self.assertRaises(TestingError):
                validate(missing)

    def test_missing_design_limits_coverage_and_does_not_execute(self):
        report = coverage_scope(has_prd=True, has_asd=True, has_function=True, has_dsd=False)
        self.assertEqual(report["layers"], ["requirement"])
        self.assertTrue(report["blind_spots"])
        self.assertEqual(report["execution"], "not-run")
        self.assertFalse(report["release_permission"])
        self.assertFalse(report["writes"])
