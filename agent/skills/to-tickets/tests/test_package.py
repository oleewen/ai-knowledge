import unittest
from pathlib import Path

import yaml

from agent.dev.evaluation.discovery import validate_routing_contract


class Package(unittest.TestCase):
    def test_entry(self):
        skill = Path(__file__).resolve().parents[1]
        manifest = yaml.safe_load((skill / "manifest.yaml").read_text())
        self.assertEqual(list(manifest["dependencies"]), ["core/engineering/sdd"])
        for path in manifest["distribution"]["include"]:
            self.assertTrue((skill / path).exists(), path)
        entry = (skill / "SKILL.md").read_text()
        self.assertTrue(yaml.safe_load(entry.split("---")[1])["disable-model-invocation"])
        client = yaml.safe_load((skill / "agents/openai.yaml").read_text())
        self.assertIs(client["policy"]["allow_implicit_invocation"], False)
        errors = validate_routing_contract(skill.parents[2])
        self.assertFalse([e for e in errors if e.startswith("to-tickets/")])
