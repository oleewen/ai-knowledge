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
    def test_nested_profile_v2_optional_tags_forms_pass_legacy_r8(self):
        for tags_line in ("", "  tags: []\n"):
            with self.subTest(tags_line=tags_line), tempfile.TemporaryDirectory(prefix="okf-v2-validation-") as temp:
                bundle = Path(temp) / "knowledge"
                entity = bundle / "application/SYS-A/APP-A/MS-A/MS-A.md"
                entity.parent.mkdir(parents=True)
                entity.write_text(
                    "---\n"
                    "ontology:\n"
                    "  full_id: APP-A/MS-A\n"
                    "  type: Microservice\n"
                    "  title: 示例微服务\n"
                    "  description: 示例\n"
                    f"{tags_line}"
                    "  timestamp: \"2026-12-10T00:00:00Z\"\n"
                    "  hierarchy: MS\n"
                    "---\n"
                    "# 示例微服务\n\n## 关系\n\n- (none)\n\n"
                    "## 跨视角\n\n- (none)\n\n## 详细说明\n\n示例\n",
                    encoding="utf-8",
                )
                validator = Validator(bundle, bundle_name="knowledge")
                errors = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                    result = validator.run()
                self.assertEqual(result, 0, errors.getvalue())
                self.assertNotIn("R8", errors.getvalue())

    def test_legacy_flat_empty_tags_still_fails_r8(self):
        with tempfile.TemporaryDirectory(prefix="okf-legacy-tags-") as temp:
            bundle = Path(temp) / "knowledge"
            entity = bundle / "application/MS-A.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(
                "---\n"
                "type: Microservice\n"
                "title: 示例微服务\n"
                "description: 示例\n"
                "tags: []\n"
                "timestamp: \"2026-12-10T00:00:00Z\"\n"
                "id: MS-A\n"
                "perspective: application\n"
                "hierarchy: MS\n"
                "layer_scope: system\n"
                "---\n"
                "# 示例微服务\n\n## 关系\n\n- (none)\n\n"
                "## 跨视角\n\n- (none)\n\n## 详细说明\n\n示例\n",
                encoding="utf-8",
            )
            validator = Validator(bundle, bundle_name="knowledge")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                result = validator.run()
            self.assertEqual(result, 1, errors.getvalue())
            self.assertIn("R8", errors.getvalue())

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


    def test_flat_v1_timestamp_must_stay_plus_0800(self):
        """Frozen v1 semantics: a flat frontmatter timestamp may not use Z."""
        with tempfile.TemporaryDirectory(prefix="okf-legacy-timestamp-") as temp:
            bundle = Path(temp) / "knowledge"
            entity = bundle / "application/MS-A.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(
                "---\n"
                "type: Microservice\n"
                "title: 示例微服务\n"
                "description: 示例\n"
                "tags: [application, MS]\n"
                'timestamp: "2026-12-10T00:00:00Z"\n'
                "id: MS-A\n"
                "perspective: application\n"
                "hierarchy: MS\n"
                "layer_scope: system\n"
                "---\n"
                "# 示例微服务\n\n## 关系\n\n- (none)\n\n"
                "## 跨视角\n\n- (none)\n\n## 详细说明\n\n示例\n",
                encoding="utf-8",
            )
            validator = Validator(bundle, bundle_name="knowledge")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                result = validator.run()
            self.assertEqual(result, 1, errors.getvalue())
            self.assertIn("R9", errors.getvalue())
            self.assertIn("+08:00", errors.getvalue())

    def test_flat_v1_plus_0800_timestamp_passes(self):
        with tempfile.TemporaryDirectory(prefix="okf-legacy-timestamp-ok-") as temp:
            bundle = Path(temp) / "knowledge"
            entity = bundle / "application/MS-A.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(
                "---\n"
                "type: Microservice\n"
                "title: 示例微服务\n"
                "description: 示例\n"
                "tags: [application, MS]\n"
                'timestamp: "2026-12-10T00:00:00+08:00"\n'
                "id: MS-A\n"
                "perspective: application\n"
                "hierarchy: MS\n"
                "layer_scope: system\n"
                "---\n"
                "# 示例微服务\n\n## 关系\n\n- (none)\n\n"
                "## 跨视角\n\n- (none)\n\n## 详细说明\n\n示例\n",
                encoding="utf-8",
            )
            validator = Validator(bundle, bundle_name="knowledge")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                result = validator.run()
            self.assertEqual(result, 0, errors.getvalue())
            self.assertNotIn("R9", errors.getvalue())

    def test_nested_profile_v2_timestamp_accepts_z(self):
        """Profile v2 follows schema.json timezone_forms, including Z."""
        with tempfile.TemporaryDirectory(prefix="okf-v2-timestamp-") as temp:
            bundle = Path(temp) / "knowledge"
            entity = bundle / "application/SYS-A/APP-A/MS-A/MS-A.md"
            entity.parent.mkdir(parents=True)
            entity.write_text(
                "---\n"
                "ontology:\n"
                "  full_id: APP-A/MS-A\n"
                "  type: Microservice\n"
                "  title: 示例微服务\n"
                "  description: 示例\n"
                "  tags: [application, MS]\n"
                '  timestamp: "2026-12-10T00:00:00Z"\n'
                "  hierarchy: MS\n"
                "---\n"
                "# 示例微服务\n\n## 关系\n\n- (none)\n\n"
                "## 跨视角\n\n- (none)\n\n## 详细说明\n\n示例\n",
                encoding="utf-8",
            )
            validator = Validator(bundle, bundle_name="knowledge")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                result = validator.run()
            self.assertEqual(result, 0, errors.getvalue())
            self.assertNotIn("R9", errors.getvalue())

if __name__ == "__main__":
    unittest.main()
