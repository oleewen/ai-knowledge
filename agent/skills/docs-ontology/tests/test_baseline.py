"""docs-ontology 只读基线：仓库真实计数回归。"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
for p in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from support import repo_root  # noqa: E402
from baseline import baseline_manifest  # noqa: E402


class BaselineCountsTest(unittest.TestCase):
    def test_repository_baseline_counts(self):
        manifest = baseline_manifest(repo_root())
        self.assertEqual(manifest["documents"], 135)
        self.assertEqual(manifest["entities"], 32)
        self.assertEqual(
            manifest["by_layer"],
            {"application": 4, "system": 14, "solution": 8, "company": 6},
        )
        self.assertRegex(manifest["sha256"], r"^[0-9a-f]{64}$")

    def test_missing_root_is_configuration_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing"
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "baseline.py"),
                    "--root",
                    str(missing),
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)

    def test_invalid_root_is_configuration_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            invalid = Path(tmp) / "not-a-directory"
            invalid.write_text("x", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "baseline.py"),
                    "--root",
                    str(invalid),
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)

    def test_empty_root_is_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "baseline.py"),
                    "--root",
                    tmp,
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
