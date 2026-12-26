"""所有技能入口必须声明四类路由行为样本。"""
from __future__ import annotations

import sys
import tempfile
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from discovery import REQUIRED_ROUTING_KINDS, discover_skills, load_routing, load_skill_description, skill_catalog, validate_routing_contract  # noqa: E402


REPO = Path(__file__).resolve().parents[4]


class RoutingCoverageTests(unittest.TestCase):
    def test_contract_reports_precise_invalid_samples_and_missing_skill_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "agent/skills/demo"
            (root / "evals").mkdir(parents=True)
            (root / "SKILL.md").touch()
            samples = [
                {"kind": "nameless", "prompt": "x", "expect": "ghost"},
                {"kind": "nameless", "prompt": "x", "expect": "ghost"},
                {"kind": "adjacent", "prompt": "x", "expect": "demo"},
                {"kind": "ambiguous", "prompt": "x", "expect": "demo"},
                {"kind": "revoke", "prompt": "x", "expect": "demo"},
            ]
            (root / "evals/routing.json").write_text(json.dumps({"samples": samples}))
            errors = validate_routing_contract(Path(tmp))
            joined = "\n".join(errors)
            self.assertIn("demo/evals/routing.json#samples[0]", joined)
            self.assertIn("duplicate", joined)
            self.assertIn("invalid expect target", joined)

    def test_discovers_exactly_36_skills(self):
        skills = discover_skills(REPO)
        self.assertEqual(len(skills), 36)
        self.assertIn("grilling", skills)

    def test_each_skill_declares_required_routing_kinds(self):
        missing = {}
        for skill in discover_skills(REPO):
            kinds = {item.get("kind") for item in load_routing(REPO, skill)}
            absent = [kind for kind in REQUIRED_ROUTING_KINDS if kind not in kinds]
            if absent:
                missing[skill] = absent
        self.assertEqual(missing, {})

    def test_catalog_includes_skill_descriptions(self):
        catalog = skill_catalog(REPO)
        self.assertIn("agent-install:", catalog)
        self.assertIn("按锁复现", catalog)
        self.assertTrue(load_skill_description(REPO, "kn-review"))
        self.assertIn("事实", load_skill_description(REPO, "kn-review"))
