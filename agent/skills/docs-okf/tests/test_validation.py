"""Validator requires only the configured knowledge tree; directory entries are not special."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_bundle import Validator


class BundleValidationTests(unittest.TestCase):
    def test_missing_root_and_directory_index_is_accepted(self):
        with tempfile.TemporaryDirectory(prefix="okf-validation-") as temp:
            bundle = Path(temp)
            knowledge = bundle / "knowledge"
            knowledge.mkdir()
            (knowledge / "real.md").write_text(
                "---\ntype: Documentation\ntitle: Real\nid: REAL\n"
                "perspective: technical\nhierarchy: MS\nlayer_scope: company\n---\n"
                "# Real\n\n## 关系\n\n- (none)\n\n## 跨视角\n\n- (none)\n\n"
                "## 详细说明\n\n示例\n",
                encoding="utf-8",
            )
            validator = Validator(bundle)
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                result = validator.run()
            self.assertEqual(result, 0, errors.getvalue())
            self.assertEqual(validator.warnings, 0, errors.getvalue())
            self.assertNotIn("index", errors.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
