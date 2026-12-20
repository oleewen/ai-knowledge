"""Public Design validate and spec-consumption APIs."""
from __future__ import annotations

from hashlib import sha256
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.sdx.architecture.handoff import allocation_digest, read_artifact  # noqa: E402
from modules.sdx.design import DesignError, consume_specs, validate  # noqa: E402


ALLOCATION = (
    "### 3.1 需求规约摘要\n"
    "| 应用 | 规约文件 | 规约描述 |\n"
    "| --- | --- | --- |\n"
    "| APP-API | FUNCTION-CASE-1-api.md | 账户能力 |\n"
)


class DesignApiTests(unittest.TestCase):
    def test_validate_missing_file_fails_closed(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "DSD-CASE.md"
            with self.assertRaises(DesignError):
                validate(missing)

    def test_formal_design_requires_function(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            asd = root / "ASD-CASE-1.md"
            asd.write_text(
                "---\nid: ASD-CASE-1\nparent: PRD-CASE-1\nversion: 1.0.0\nstatus: approved\n---\n"
                + ALLOCATION,
                encoding="utf-8",
            )
            dsd = root / "DSD-CASE-1.md"
            dsd.write_text(
                "---\nid: DSD-CASE-1\nparent: FUNCTION-CASE-1-api\nversion: 1.0.0\nstatus: draft\n---\n",
                encoding="utf-8",
            )
            allocation, _ = allocation_digest(read_artifact(asd, "ASD"))
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps({
                "schema_version": 1,
                "allocation_sha256": allocation,
                "asd": {
                    "path": asd.name, "id": asd.stem, "version": "1.0.0",
                    "sha256": sha256(asd.read_bytes()).hexdigest(),
                },
                "functions": [],
                "designs": [],
            }), encoding="utf-8")
            before = dsd.read_bytes()
            with self.assertRaisesRegex(DesignError, "FUNCTION"):
                consume_specs(dsd, baseline)
            self.assertEqual(dsd.read_bytes(), before)
