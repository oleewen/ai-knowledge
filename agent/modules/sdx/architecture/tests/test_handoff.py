from hashlib import sha256
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.sdx.architecture.handoff import allocation_digest, read_artifact, verify_handoff  # noqa: E402


class HandoffTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.asd = self.make("ASD-CASE-1", "PRD-CASE-1", self.allocation("FUNCTION-CASE-1-api.md"))
        self.function = self.make("FUNCTION-CASE-1-api", "ASD-CASE-1")
        self.prd = self.make("PRD-CASE-1", "FEATURE-CASE")
        self.tdd = self.make("TDD-CASE-1", "PRD-CASE-1", status="draft")
        self.baseline = self.root / "baseline.json"

    def allocation(self, pointer):
        return ("### 3.1 需求规约摘要\n"
                "| 应用 | 规约文件 | 规约描述 |\n"
                "| --- | --- | --- |\n"
                f"| APP-API | {pointer} | 账户能力 |\n")

    def make(self, identity, parent, body="", *, status="approved"):
        path = self.root / f"{identity}.md"
        path.write_text(
            f"---\nid: {identity}\nparent: {parent}\nversion: 1.0.0\nstatus: {status}\n---\n{body}",
            encoding="utf-8",
        )
        return path

    def reference(self, path):
        return {"path": path.name, "id": path.stem, "version": "1.0.0",
                "sha256": sha256(path.read_bytes()).hexdigest()}

    def plan(self, functions=None, designs=()):
        allocation, _ = allocation_digest(read_artifact(self.asd, "ASD"))
        self.baseline.write_text(json.dumps({
            "schema_version": 1, "allocation_sha256": allocation,
            "asd": self.reference(self.asd), "prd": self.reference(self.prd),
            "functions": [self.reference(path) for path in (
                [self.function] if functions is None else functions
            )], "designs": [self.reference(path) for path in designs],
        }), encoding="utf-8")

    def test_single_service_requires_actual_function(self):
        self.plan([])
        with self.assertRaisesRegex(ValueError, "缺少.*FUNCTION-CASE-1-api"):
            verify_handoff("ASD", self.asd, self.baseline)
        self.function.unlink()
        with self.assertRaisesRegex(ValueError, "无法读取 FUNCTION"):
            baseline = json.loads(self.baseline.read_text())
            baseline["functions"] = [{"path": self.function.name, "id": self.function.stem,
                                      "version": "1.0.0", "sha256": "0" * 64}]
            self.baseline.write_text(json.dumps(baseline))
            verify_handoff("ASD", self.asd, self.baseline)

    def test_allocation_hash_does_not_depend_on_pointer(self):
        original, _ = allocation_digest(read_artifact(self.asd, "ASD"))
        content = self.asd.read_bytes()
        self.make("ASD-CASE-1", "PRD-CASE-1", self.allocation("待建"))
        updated, _ = allocation_digest(read_artifact(self.asd, "ASD"))
        self.assertEqual(original, updated)
        self.assertNotEqual(sha256(content).digest(), sha256(self.asd.read_bytes()).digest())

    def test_each_function_version_and_digest_is_checked(self):
        second = self.make("FUNCTION-CASE-1-web", "ASD-CASE-1")
        self.asd.write_text(self.asd.read_text() + f"| APP-WEB | {second.name} | Web 能力 |\n")
        self.plan([self.function, second])
        self.assertEqual(verify_handoff("FUNCTION", second, self.baseline), [])
        original = second.read_text()
        second.write_text(original.replace("1.0.0", "1.0.1"))
        with self.assertRaisesRegex(ValueError, "版本不匹配: FUNCTION-CASE-1-web"):
            verify_handoff("ASD", self.asd, self.baseline)
        second.write_text(original + "修改内容\n")
        with self.assertRaisesRegex(ValueError, "摘要不匹配: FUNCTION-CASE-1-web"):
            verify_handoff("ASD", self.asd, self.baseline)

    def test_tdd_preserves_coverage_gap_until_design_is_readable_and_verified(self):
        self.plan()
        self.assertEqual(verify_handoff("TDD", self.tdd, self.baseline), [self.function.stem])
        design = self.make("DSD-CASE-1", self.function.stem)
        self.assertEqual(verify_handoff("DSD", design, self.baseline), [])
        self.plan(designs=[design])
        self.assertEqual(verify_handoff("TDD", self.tdd, self.baseline), [])
        design.unlink()
        with self.assertRaisesRegex(ValueError, "无法读取 DSD"):
            verify_handoff("TDD", self.tdd, self.baseline)
