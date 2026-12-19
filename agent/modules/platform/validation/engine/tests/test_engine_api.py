"""Engine tests: discovery, cycles, timeouts, fail-first, exit codes, read-only."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.validation import engine as e  # noqa: E402


class EngineApiTests(unittest.TestCase):
    def test_legacy_run_checks_missing_required_is_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.yaml").write_text("validators: [structure, relations]\n", encoding="utf-8")
            result = e.run_checks({"root": root, "required": ["structure", "relations"]},
                                  {"structure": lambda: {"status": "pass"}})
            relations = [i for i in result if i["check"] == "relations"]
            self.assertEqual(relations[0]["status"], "incomplete")

    def test_fail_takes_priority_over_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.yaml").write_text("validators: [structure, relations]\n", encoding="utf-8")
            result = e.run_checks(
                {"root": root, "required": ["structure", "relations", "coverage"]},
                {"structure": lambda: {"status": "pass"},
                 "relations": lambda: {"status": "fail", "reason": "关系失败"}},
            )
            statuses = [i["status"] for i in result]
            self.assertEqual(statuses[0], "fail")
            self.assertIn("incomplete", statuses)

    def test_discover_reports_duplicate_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.yaml").write_text("name: pkg\nversion: 1\nvalidators: [x]\n", encoding="utf-8")
            (root / "b.yaml").write_text("name: pkg\nversion: 2\nvalidators: [x]\n", encoding="utf-8")
            entries = e.discover([root / "a.yaml", root / "b.yaml"])
            conflicts = [i for i in entries if i.get("conflict")]
            self.assertEqual(len(conflicts), 1)
            self.assertEqual(conflicts[0]["identity"], "pkg#x")

    def test_validate_blocks_cycles_and_reports_timeout(self):
        result = e.validate(
            {"required": ["a", "b"]},
            {"a": lambda: {"status": "pass"}, "b": lambda: {"status": "pass"}},
            dependencies={"a": ["b"], "b": ["a"]},
        )
        self.assertTrue(result["cycles"])
        self.assertEqual({i["status"] for i in result["checks"]}, {"not_run"})
        self.assertEqual(result["exit_code"], 2)

        slow = e.validate({"required": ["s"]}, {"s": lambda: {"status": "pass"}}, timeout_s={"s": -1})
        self.assertEqual(slow["checks"][0]["status"], "incomplete")
        self.assertEqual(slow["exit_code"], 2)

    def test_aggregate_exit_codes(self):
        self.assertEqual(e.aggregate([{"check": "a", "status": "pass"}])["exit_code"], 0)
        self.assertEqual(e.aggregate([{"check": "a", "status": "incomplete"}])["exit_code"], 2)
        self.assertEqual(e.aggregate([{"check": "a", "status": "fail"},
                                      {"check": "b", "status": "incomplete"}])["exit_code"], 1)

    def test_validate_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = sorted(p.name for p in root.iterdir())
            e.validate({"root": root, "required": ["a"]}, {"a": lambda: {"status": "pass"}})
            self.assertEqual(sorted(p.name for p in root.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
