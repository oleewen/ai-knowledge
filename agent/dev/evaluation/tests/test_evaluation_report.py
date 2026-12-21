"""评测报告必须把未跑的模型行为记为 not-run，不得汇总为通过。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(REPO / "agent") not in sys.path:
    sys.path.insert(0, str(REPO / "agent"))

from run import routing_assertions  # noqa: E402
from modules.core.development.evaluation import evaluate  # noqa: E402


class EvaluationReportTests(unittest.TestCase):
    def test_deterministic_routing_cannot_replace_model_behavior(self):
        assertions = routing_assertions(REPO)
        report = evaluate("agent-install", "2026.12.19.1", assertions)
        behavior = [item for item in assertions if item["id"] == "model-behavior"]
        self.assertEqual(len(behavior), 1)
        self.assertEqual(behavior[0]["status"], "not-run")
        self.assertEqual(report["status"], "not-run")
        self.assertFalse(any(item["status"] == "fail" for item in assertions if item["id"] != "model-behavior"))
        kinds = [item["id"] for item in assertions if item["id"].endswith((":nameless", ":adjacent", ":ambiguous", ":revoke"))]
        self.assertEqual(len(kinds), 34 * 4)

    def test_serial_and_parallel_paths_share_evaluation_context(self):
        from unittest import mock
        import run as run_module

        seen = []

        def fake_behavior(context, skill):
            seen.append((context, skill))
            return [], "completed"

        with mock.patch.object(run_module, "_behavior_for_skill", side_effect=fake_behavior):
            for jobs in (1, 4):
                run_module.behavior_assertions(REPO, 10, "model", limit=2, jobs=jobs)

        skills = run_module.discover_skills(REPO)[:2]
        self.assertEqual([skill for _context, skill in seen], [*skills, *skills])
        contexts = [context for context, _skill in seen]
        self.assertTrue(all(isinstance(context, run_module.EvaluationContext) for context in contexts))
        self.assertIs(contexts[0], contexts[1])
        self.assertIs(contexts[2], contexts[3])
        for context in contexts:
            self.assertEqual(context.repo, REPO)
            self.assertEqual(context.skills, run_module.discover_skills(REPO))
            self.assertEqual(context.timeout, 10)
            self.assertEqual(context.model, "model")
            self.assertEqual(context.catalog, run_module.skill_catalog(REPO))
            self.assertIsNone(context.adapter)

    def test_behavior_jobs_keeps_order(self):
        from unittest import mock
        import run as run_module

        calls = []

        def fake_batch(prompts, skills, timeout, model, catalog, **kwargs):
            calls.append(prompts)
            return {"status": "completed", "choices": {1: "a", 2: "b", 3: "c", 4: "d"}, "error": ""}

        with mock.patch.object(run_module, "_codex_batch", side_effect=fake_batch):
            rows = run_module.behavior_assertions(REPO, 10, "model", limit=2, jobs=4)

        self.assertEqual(len(calls), 2)
        behavior = [row for row in rows if row["id"].endswith(":behavior")]
        self.assertEqual(len(behavior), 8)
        ids = [row["id"].split(":")[0] for row in behavior]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(ids[:4], [ids[0]] * 4)
        self.assertEqual(ids[4:], [ids[4]] * 4)

