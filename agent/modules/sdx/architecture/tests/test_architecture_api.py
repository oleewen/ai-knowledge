"""Public Architecture APIs for ASD allocation, FUNCTION coverage and snapshots."""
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

from modules.sdx.architecture import (  # noqa: E402
    ArchitectureError,
    check_formal_delivery,
    design_snapshot,
    validate_asd,
    validate_function,
)
from modules.sdx.architecture.handoff import allocation_digest, read_artifact  # noqa: E402


ALLOCATION = (
    "### 3.1 需求规约摘要\n"
    "| 应用 | 规约文件 | 规约描述 |\n"
    "| --- | --- | --- |\n"
    "| APP-API | {pointer} | 账户能力 |\n"
)


class ArchitectureApiTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.asd = self.make("ASD-CASE-1", "PRD-CASE-1", ALLOCATION.format(pointer="FUNCTION-CASE-1-api.md"))
        self.function = self.make("FUNCTION-CASE-1-api", "ASD-CASE-1")
        self.prd = self.make("PRD-CASE-1", "FEATURE-CASE")
        self.baseline = self.root / "baseline.json"

    def make(self, identity, parent, body="", *, status="approved"):
        path = self.root / f"{identity}.md"
        path.write_text(
            f"---\nid: {identity}\nparent: {parent}\nversion: 1.0.0\nstatus: {status}\n---\n{body}",
            encoding="utf-8",
        )
        return path

    def reference(self, path):
        return {
            "path": path.name,
            "id": path.stem,
            "version": "1.0.0",
            "sha256": sha256(path.read_bytes()).hexdigest(),
        }

    def plan(self, functions=None):
        allocation, _ = allocation_digest(read_artifact(self.asd, "ASD"))
        self.baseline.write_text(json.dumps({
            "schema_version": 1,
            "allocation_sha256": allocation,
            "asd": self.reference(self.asd),
            "prd": self.reference(self.prd),
            "functions": [self.reference(path) for path in (
                [self.function] if functions is None else functions
            )],
            "designs": [],
        }), encoding="utf-8")

    def test_design_snapshot_excludes_function_bytes(self):
        first = design_snapshot(self.asd)
        original = self.asd.read_bytes()
        self.make("ASD-CASE-1", "PRD-CASE-1", ALLOCATION.format(pointer="待建"))
        second = design_snapshot(self.asd)
        self.assertEqual(first["allocation_sha256"], second["allocation_sha256"])
        self.assertNotEqual(sha256(original).hexdigest(), sha256(self.asd.read_bytes()).hexdigest())
        self.assertEqual(first["status"], "pending")
        self.assertFalse(first["writes"])

    def test_single_service_formal_delivery_requires_function(self):
        self.plan([])
        with self.assertRaisesRegex(ArchitectureError, "FUNCTION"):
            check_formal_delivery(self.asd, self.baseline)
        self.plan([self.function])
        report = check_formal_delivery(self.asd, self.baseline)
        self.assertTrue(report["ready"])
        self.assertEqual(report["functions"], [self.function.stem])
        self.assertFalse(report["writes"])

    def test_validate_asd_and_function_are_read_only(self):
        missing = self.root / "missing.md"
        with self.assertRaises(ArchitectureError):
            validate_asd(missing)
        before = self.asd.read_bytes()
        result = validate_asd(self.asd)
        self.assertIn("ok", result)
        self.assertEqual(self.asd.read_bytes(), before)
        before_fn = self.function.read_bytes()
        result_fn = validate_function(self.function)
        self.assertIn("ok", result_fn)
        self.assertEqual(self.function.read_bytes(), before_fn)


class ArchitectureApiImportTests(unittest.TestCase):
    def test_public_exports_exist(self):
        from modules.sdx import architecture

        for name in (
            "validate_asd",
            "validate_function",
            "design_snapshot",
            "check_formal_delivery",
            "allocation_digest",
            "verify_handoff",
            "derive_labels",
        ):
            self.assertTrue(hasattr(architecture, name), name)
