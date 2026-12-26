import unittest
from pathlib import Path

import yaml

from agent.dev.evaluation.discovery import validate_routing_contract

SKILL = Path(__file__).resolve().parents[1]


class InvocationTest(unittest.TestCase):
    def test_invocation_and_routing(self):
        meta = yaml.safe_load((SKILL / "SKILL.md").read_text().split("---", 2)[1])
        client = yaml.safe_load((SKILL / "agents/openai.yaml").read_text())
        self.assertEqual(meta["name"], "to-spec")
        self.assertIs(meta.get("disable-model-invocation", False), True)
        implicit = client.get("policy", {}).get("allow_implicit_invocation", True)
        self.assertIs(implicit, False)
        errors = validate_routing_contract(SKILL.parents[2])
        self.assertEqual([e for e in errors if e.startswith("to-spec/")], [])

    def test_installed_reading_path(self):
        import re

        package = yaml.safe_load((SKILL / "manifest.yaml").read_text())
        self.assertEqual(package["name"], SKILL.name)
        included = package["distribution"]["include"]
        for path in ["SKILL.md", "references", "agents/openai.yaml"]:
            self.assertIn(path, included)
        entry = (SKILL / "SKILL.md").read_text()
        links = re.findall(r"\]\(([^)]+)\)", entry)
        for name in ("workflow", "gates", "gotchas"):
            path = f"references/{name}.md"
            self.assertIn(path, links)
            self.assertTrue((SKILL / path).is_file())

    def test_shared_spec_is_distributed(self):
        module = SKILL.parents[1] / "modules/core/engineering/sdd"
        package = yaml.safe_load((module / "manifest.yaml").read_text())
        template = package["exports"]["spec"]
        self.assertIn(template, package["distribution"]["include"])
        meta = yaml.safe_load((module / template).read_text().split("---", 2)[1])
        self.assertEqual(meta["labels"], [])
        self.assertTrue({"feature", "baseline", "title", "date"} <= meta.keys())
        self.assertFalse({"id", "status", "blocked_by"} & meta.keys())
