from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class StageContract(unittest.TestCase):
    def test_shared_spec_is_distributed(self):
        module = ROOT
        package = yaml.safe_load((module / "manifest.yaml").read_text())
        template = package["exports"]["spec"]
        self.assertIn(template, package["distribution"]["include"])
        meta = yaml.safe_load((module / template).read_text().split("---", 2)[1])
        self.assertEqual(meta["labels"], [])
        self.assertTrue({"feature", "baseline", "title", "date"} <= meta.keys())
        self.assertFalse({"id", "status", "blocked_by"} & meta.keys())

    def test_requirements_route_reuses_confirmed_sources(self):
        refs = ROOT / "references"
        stage = (refs / "stages/requirements.md").read_text()
        for name in ("clarification", "specification"):
            link = f"capabilities/{name}.md"
            self.assertIn(f"](../{link})", stage)
            self.assertIn(f"]({link})", (refs / "README.md").read_text())
            self.assertTrue((refs / link).is_file())
        spec = (ROOT / "assets/spec-template.md").read_text()
        self.assertIn("确认依据", spec)
        self.assertIn("受阻行为", spec)
