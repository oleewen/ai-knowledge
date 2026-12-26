import json
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class Package(unittest.TestCase):
    def test_runtime_and_routing(self):
        manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        self.assertEqual(list(manifest["dependencies"]), ["core/engineering/sdd"])
        for path in manifest["distribution"]["include"]:
            self.assertTrue((ROOT / path).exists(), path)
        skill = (ROOT / "SKILL.md").read_text()
        front = yaml.safe_load(skill.split("---")[1])
        self.assertEqual(front["name"], "implement-spec")
        self.assertIs(front["disable-model-invocation"], True)
        client = yaml.safe_load((ROOT / "agents/openai.yaml").read_text())
        self.assertIs(client["policy"]["allow_implicit_invocation"], False)
        for doc in [ROOT / "SKILL.md", *(ROOT / "references").glob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
                self.assertTrue((doc.parent / link).is_file(), link)
        cases = json.loads((ROOT / "evals/routing.json").read_text())["samples"]
        self.assertEqual({c["kind"]: c["expect"] for c in cases},
                         dict(nameless="implement-spec", adjacent="implement",
                              ambiguous="clarify", revoke="stop"))
