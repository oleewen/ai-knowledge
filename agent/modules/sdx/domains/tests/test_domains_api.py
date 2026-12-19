"""Public Domains validate API."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from modules.sdx.domains import DomainsError, validate


class DomainsApiTests(unittest.TestCase):
    def test_validate_missing_file_fails_closed(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "DOMAIN-MAP.md"
            with self.assertRaises(DomainsError):
                validate(missing)

    def test_validate_is_read_only(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "DOMAIN-MAP.md"
            original = "# Domain map\n"
            target.write_text(original, encoding="utf-8")
            result = validate(target)
            self.assertIn("ok", result)
            self.assertFalse(result["writes"])
            self.assertEqual(target.read_text(encoding="utf-8"), original)
