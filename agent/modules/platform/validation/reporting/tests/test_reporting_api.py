"""Reporting tests: selection/redaction never alter verdicts; HTML escapes; compare."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.validation import reporting as r  # noqa: E402

PAYLOAD = {
    "status": "FAIL",
    "exit_code": 1,
    "checks": [
        {"check": "structure", "status": "fail", "reason": "字段缺失", "path": "a.md"},
        {"check": "relations", "status": "pass", "reason": "ok", "token": "secret-value"},
    ],
    "counts": {"pass": 1, "fail": 1, "incomplete": 0},
}


class ReportingApiTests(unittest.TestCase):
    def test_selection_keeps_top_level_verdict(self):
        filtered = r.select(PAYLOAD, status="fail")
        self.assertEqual(filtered["status"], "FAIL")
        self.assertEqual(filtered["exit_code"], 1)
        self.assertEqual(len(filtered["checks"]), 1)

    def test_redaction_masks_sensitive_keys_only(self):
        masked = r.redact(PAYLOAD)
        self.assertEqual(masked["status"], "FAIL")
        self.assertEqual(masked["checks"][0]["path"], "***")
        self.assertEqual(masked["checks"][1]["token"], "***")
        self.assertEqual(masked["checks"][0]["reason"], "字段缺失")

    def test_html_is_escaped(self):
        payload = {"status": "FAIL", "checks": [{"check": "<script>x</script>",
                                                 "status": "fail", "reason": "&"}]}
        html = r.render_html(payload)
        self.assertNotIn("<script>x</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_markdown_has_seven_chapters(self):
        text = r.render_markdown(PAYLOAD)
        for chapter in r.MARKDOWN_CHAPTERS:
            self.assertIn(f"## {chapter}", text)

    def test_compare_never_marks_unrechecked_as_resolved(self):
        previous = {"checks": [{"check": "a", "status": "fail"},
                               {"check": "b", "status": "fail"}]}
        current = {"checks": [{"check": "a", "status": "pass"}]}
        diff = r.compare(previous, current)
        self.assertEqual(diff["resolved"], ["a"])
        self.assertEqual(diff["unrechecked"], ["b"])
        self.assertNotIn("b", diff["resolved"])

    def test_unknown_format_rejected(self):
        with self.assertRaises(ValueError):
            r.render(PAYLOAD, fmt="pdf")


if __name__ == "__main__":
    unittest.main()
