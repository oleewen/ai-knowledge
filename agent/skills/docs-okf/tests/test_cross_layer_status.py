"""Validation status tests for cross-layer relation edges."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

TOOLS_DIR = Path(__file__).resolve().parents[3] / "scripts" / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from knowledge_validation import relations  # noqa: E402
from knowledge_validation.core import Report  # noqa: E402


def _entity(identity: str, edges: list[tuple[str, str, str]]) -> dict:
    return {
        "id": identity,
        "full_id": identity,
        "path": Path("/tmp") / (identity + ".md"),
        "root": Path("/tmp"),
        "valid": True,
        "selected": True,
        "edges": edges,
        "declarations": {verb for verb, _target, _section in edges},
        "meta": {},
    }


class CrossLayerReverseStatusTests(unittest.TestCase):
    def test_ts_to_tpl_reverse_uses_layer_cross_status(self) -> None:
        source = _entity("TS-A", [("implements_to", "TPL-A", "关系")])
        target = _entity("TPL-A", [])
        report = Report()
        report.context = {"bundle": "/tmp"}

        relations.check(
            report,
            [source, target],
            lambda _target, _index, _source: (target, "PASS", "target resolved"),
            lambda _kind: "technical",
        )

        reverse = [item for item in report.checks if item["rule"] == "relations.reverse"]
        self.assertEqual([item["status"] for item in reverse], ["LAYER_CROSS"])
        result = report.finish()
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["summary"]["LAYER_CROSS"], 1)
        self.assertEqual(result["summary"]["NOT_APPLICABLE"], 0)

    def test_pd_to_sys_reverse_uses_layer_cross_status(self) -> None:
        source = _entity("PD-A", [("uses_to", "SYS-A", "跨视角")])
        target = _entity("SYS-A", [])
        report = Report()
        report.context = {"bundle": "/tmp"}

        relations.check(
            report,
            [source, target],
            lambda _target, _index, _source: (target, "PASS", "target resolved"),
            lambda _kind: "application",
        )

        reverse = [item for item in report.checks if item["rule"] == "relations.reverse"]
        self.assertIn("LAYER_CROSS", [item["status"] for item in reverse])
        self.assertNotIn("NOT_APPLICABLE", [item["status"] for item in reverse])


if __name__ == "__main__":
    unittest.main()
