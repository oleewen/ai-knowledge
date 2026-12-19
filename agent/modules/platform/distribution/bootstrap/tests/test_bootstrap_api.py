"""Bootstrap tests: agent/docs/both stages, blocking, agent preservation, resume."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import bootstrap as b  # noqa: E402


class BootstrapApiTests(unittest.TestCase):
    def test_components_select_stages(self):
        self.assertEqual(b.stages_for("agent"), ("agent", "completion"))
        self.assertEqual(b.stages_for("docs"), ("knowledge", "completion"))
        self.assertEqual(b.stages_for("both"), ("agent", "knowledge", "completion"))
        with self.assertRaises(b.BootstrapError):
            b.stages_for("nope")

    def test_preview_is_zero_write(self):
        plan = b.preview("both")
        self.assertFalse(plan["writes"])
        self.assertEqual(plan["stages"], ["agent", "knowledge", "completion"])

    def test_agent_failure_blocks_knowledge(self):
        def agent():
            raise RuntimeError("agent boom")

        result = b.orchestrate("both", {"agent": agent, "knowledge": lambda: None,
                                        "completion": lambda: None})
        statuses = {item["name"]: item["status"] for item in result["stages"]}
        self.assertEqual(statuses["agent"], "failed")
        self.assertEqual(statuses["knowledge"], "pending")
        self.assertFalse(result["agent_preserved"])

    def test_knowledge_failure_preserves_agent_and_resumes(self):
        calls = []

        def knowledge():
            calls.append("knowledge")
            if len(calls) == 1:
                raise RuntimeError("knowledge boom")

        first = b.orchestrate("both", {"agent": lambda: None, "knowledge": knowledge,
                                       "completion": lambda: None})
        statuses = {item["name"]: item["status"] for item in first["stages"]}
        self.assertEqual(statuses["agent"], "done")
        self.assertEqual(statuses["knowledge"], "failed")
        self.assertTrue(first["agent_preserved"])

        second = b.orchestrate("both", {"agent": lambda: None, "knowledge": knowledge,
                                        "completion": lambda: None},
                               resume=b.resume_from(first))
        statuses2 = {item["name"]: item["status"] for item in second["stages"]}
        self.assertEqual(statuses2["agent"], "done")
        self.assertEqual(statuses2["knowledge"], "done")
        self.assertEqual(statuses2["completion"], "done")
        self.assertEqual(len(calls), 2)  # agent not re-run

    def test_missing_stage_runner_fails_closed(self):
        result = b.orchestrate("agent", {})
        statuses = {item["name"]: item["status"] for item in result["stages"]}
        self.assertEqual(statuses["agent"], "failed")


if __name__ == "__main__":
    unittest.main()
