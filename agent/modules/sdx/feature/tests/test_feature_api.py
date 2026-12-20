"""Public Feature validate API."""
from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.sdx.feature import FeatureError, validate  # noqa: E402


class FeatureApiTests(unittest.TestCase):
    def test_validate_missing_file_fails_closed(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "FEATURE-CASE.md"
            with self.assertRaises(FeatureError):
                validate(missing)

    def test_validate_is_read_only(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "FEATURE-CASE.md"
            original = "# Feature\n"
            target.write_text(original, encoding="utf-8")
            result = validate(target)
            self.assertIn("ok", result)
            self.assertFalse(result["writes"])
            self.assertEqual(target.read_text(encoding="utf-8"), original)
