"""docs-ontology 状态契约：空实体集关闭、聚合与退出码、用法错误。"""
from __future__ import annotations

import io
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = TESTS_DIR.parents[3]
for p in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from ontology.status import ValidationStatus, aggregate_status, exit_code  # noqa: E402
import validate as validate_script  # noqa: E402


class StatusContractTests(unittest.TestCase):
    def test_empty_entity_set_is_not_run(self):
        self.assertEqual(aggregate_status([]), ValidationStatus.NOT_RUN)
        self.assertEqual(exit_code(ValidationStatus.NOT_RUN), 2)

    def test_validate_empty_selected_entity_set_is_not_run(self):
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as temporary:
            docs = Path(temporary) / "docs"
            (docs / "knowledge").mkdir(parents=True)
            (docs / "ontology").mkdir(parents=True)
            schema = json.loads((REPO_ROOT / "agent/modules/knowledge/ontology/model/templates/schema-template.json").read_text(encoding="utf-8"))
            schema["ontology_id"] = "ai-knowledge/domain/status-test"
            schema["namespace"] = "urn:ai-knowledge:domain:status-test:"
            schema["extends"]["sha256"] = hashlib.sha256(
                (REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json").read_bytes()
            ).hexdigest()
            (docs / "ontology/schema.json").write_text(json.dumps(schema), encoding="utf-8")
            with redirect_stdout(output):
                code = validate_script.main(["--docs-dir", str(docs), "--skip-examples"])
        self.assertEqual(code, 2)
        self.assertIn("[NOT_RUN]", output.getvalue())

    def test_status_aggregation_and_exit_codes(self):
        # PASS 与 NOT_APPLICABLE 聚合为 PASS / 0
        self.assertEqual(
            aggregate_status([ValidationStatus.PASS, ValidationStatus.NOT_APPLICABLE]),
            ValidationStatus.PASS,
        )
        self.assertEqual(exit_code(ValidationStatus.PASS), 0)
        self.assertEqual(exit_code(ValidationStatus.NOT_APPLICABLE), 0)
        self.assertEqual(exit_code(ValidationStatus.LAYER_CROSS), 0)
        # FAIL 支配
        self.assertEqual(
            aggregate_status([ValidationStatus.PASS, ValidationStatus.FAIL]),
            ValidationStatus.FAIL,
        )
        self.assertEqual(exit_code(ValidationStatus.FAIL), 1)
        # UNVERIFIED 与 NOT_RUN 均产生 2
        self.assertEqual(exit_code(ValidationStatus.UNVERIFIED), 2)
        self.assertEqual(exit_code(ValidationStatus.NOT_RUN), 2)
        self.assertEqual(
            aggregate_status([ValidationStatus.PASS, ValidationStatus.UNVERIFIED]),
            ValidationStatus.UNVERIFIED,
        )
        self.assertEqual(
            aggregate_status([ValidationStatus.PASS, ValidationStatus.NOT_RUN]),
            ValidationStatus.NOT_RUN,
        )

    def test_query_exit_codes_are_centralized(self):
        from ontology.status import QueryStatus, query_exit_code

        self.assertEqual(query_exit_code(QueryStatus.PASS), 0)
        self.assertEqual(query_exit_code(QueryStatus.NOT_FOUND), 1)
        self.assertEqual(query_exit_code(QueryStatus.UNVERIFIED), 2)
        self.assertEqual(query_exit_code(QueryStatus.AMBIGUOUS), 3)
        self.assertEqual(query_exit_code(QueryStatus.UNSUPPORTED), 3)

    def test_usage_error_exit_3(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "baseline.py"), "--definitely-not-a-flag"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)

    def test_validate_usage_error_exit_3(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "validate.py"), "--definitely-not-a-flag"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
