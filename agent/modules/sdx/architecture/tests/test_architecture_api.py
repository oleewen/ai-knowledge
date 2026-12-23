"""Public Architecture APIs for ASD allocation, FSD coverage and snapshots."""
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
    validate_fsd,
)
from modules.sdx.architecture.handoff import allocation_digest, read_artifact  # noqa: E402


ALLOCATION = (
    "### 3.1 需求规约摘要\n"
    "| 应用 | 规约文件 | 规约描述 |\n"
    "| --- | --- | --- |\n"
    "| APP-API | fsds/{pointer} | 账户能力 |\n"
)


class ArchitectureApiTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.asd = self.make("ASD-CASE-1", "PRD-CASE-1", ALLOCATION.format(pointer="FSD-CASE-1-case-api.md"))
        self.fsd = self.make("FSD-CASE-1-case-api", "ASD-CASE-1")
        self.prd = self.make("PRD-CASE-1", "SRS-CASE")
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
            "path": str(path.resolve()),
            "id": path.stem,
            "version": "1.0.0",
            "sha256": sha256(path.read_bytes()).hexdigest(),
        }

    def plan(self, fsds=None):
        allocation, _ = allocation_digest(read_artifact(self.asd, "ASD"))
        self.baseline.write_text(json.dumps({
            "schema_version": 1,
            "allocation_sha256": allocation,
            "asd": self.reference(self.asd),
            "prd": self.reference(self.prd),
            "fsds": [self.reference(path) for path in (
                [self.fsd] if fsds is None else fsds
            )],
            "designs": [],
        }), encoding="utf-8")

    def test_design_snapshot_excludes_fsd_bytes(self):
        first = design_snapshot(self.asd)
        original = self.asd.read_bytes()
        self.make("ASD-CASE-1", "PRD-CASE-1", ALLOCATION.format(pointer="待建"))
        second = design_snapshot(self.asd)
        self.assertEqual(first["allocation_sha256"], second["allocation_sha256"])
        self.assertNotEqual(sha256(original).hexdigest(), sha256(self.asd.read_bytes()).hexdigest())
        self.assertEqual(first["status"], "pending")
        self.assertFalse(first["writes"])

    def test_single_service_formal_delivery_requires_fsd(self):
        self.plan([])
        with self.assertRaisesRegex(ArchitectureError, "FSD"):
            check_formal_delivery(self.asd, self.baseline)
        self.plan([self.fsd])
        report = check_formal_delivery(self.asd, self.baseline)
        self.assertTrue(report["ready"])
        self.assertEqual(report["fsds"], [self.fsd.stem])
        self.assertFalse(report["writes"])

    def test_validate_fsd_with_baseline_rejects_digest_drift(self):
        # Structural fixture lives under the required fsds layout for this API test.
        req = self.root / "requirements" / "REQUIREMENT-CASE" / "MVP-1" / "fsds"
        req.mkdir(parents=True)
        app = self.root / "knowledge" / "application" / "APP-CASE" / "MS-API"
        app.mkdir(parents=True)
        (app / "APP-CASE.md").write_text(
            "---\nontology:\n  version: 1\n  id: APP-CASE\n  hierarchy: APP\n---\n# App\n",
            encoding="utf-8",
        )
        (app / "MS-API.md").write_text(
            "---\nontology:\n  version: 1\n  id: APP-CASE/MS-API\n  hierarchy: MS\n---\n# MS\n",
            encoding="utf-8",
        )
        fsd = req / "FSD-CASE-1-case-api.md"
        fsd.write_text("""---
id: "FSD-CASE-1-case-api"
title: "验收"
version: "1.0.0"
status: "approved"
created: "2026-12-23"
updated: "2026-12-23"
author: "test"
reviewers: []
parent: "ASD-CASE-1"
refs: ["../PRD-CASE-1.md"]
scope:
  fr: ["FR-001"]
  uc: ["UC-001"]
  br: ["BR-001"]
  ex: ["EX-001"]
---
# FSD
## 1. 功能范围
## 2. 业务术语与概念
## 3. 功能条目（FR）
## 4. 用例条目（UC）
## 5. 接口契约
## 6. 元数据
""", encoding="utf-8")
        allocation, _ = allocation_digest(read_artifact(self.asd, "ASD"))
        self.baseline.write_text(json.dumps({
            "schema_version": 1, "allocation_sha256": allocation,
            "asd": self.reference(self.asd), "prd": self.reference(self.prd),
            "fsds": [self.reference(fsd)], "designs": [],
        }), encoding="utf-8")
        self.assertTrue(validate_fsd(fsd, baseline_path=self.baseline)["ok"])
        fsd.write_text(fsd.read_text(encoding="utf-8") + "changed\n", encoding="utf-8")
        self.assertFalse(validate_fsd(fsd, baseline_path=self.baseline)["ok"])

    def test_validate_asd_and_fsd_are_read_only(self):
        missing = self.root / "missing.md"
        with self.assertRaises(ArchitectureError):
            validate_asd(missing)
        before = self.asd.read_bytes()
        result = validate_asd(self.asd)
        self.assertIn("ok", result)
        self.assertEqual(self.asd.read_bytes(), before)
        before_fn = self.fsd.read_bytes()
        result_fn = validate_fsd(self.fsd)
        self.assertIn("ok", result_fn)
        self.assertEqual(self.fsd.read_bytes(), before_fn)


class ArchitectureApiImportTests(unittest.TestCase):
    def test_public_exports_exist(self):
        from modules.sdx import architecture

        for name in (
            "validate_asd",
            "validate_fsd",
            "design_snapshot",
            "check_formal_delivery",
            "allocation_digest",
            "verify_handoff",
            "derive_labels",
        ):
            self.assertTrue(hasattr(architecture, name), name)
