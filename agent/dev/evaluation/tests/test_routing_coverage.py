"""34 个技能入口必须声明四类路由行为样本。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from discovery import REQUIRED_ROUTING_KINDS, discover_skills, load_routing, load_skill_description, skill_catalog  # noqa: E402


REPO = Path(__file__).resolve().parents[4]


class RoutingCoverageTests(unittest.TestCase):
    def test_discovers_exactly_34_skills(self):
        skills = discover_skills(REPO)
        self.assertEqual(len(skills), 34)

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
