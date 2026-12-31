from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]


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

    def test_design_handoff_from_stage_to_distributed_template(self):
        package = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        template = package["exports"]["design_template"]
        self.assertIn(template, package["distribution"]["include"])
        refs = ROOT / "references"
        stage = (refs / "stages/development.md").read_text()
        self.assertIn("](../capabilities/design.md)", stage)
        guide = (refs / "capabilities/design.md").read_text()
        self.assertIn(f"](../../{template})", guide)
        draft = (ROOT / template).read_text()
        for field in ("责任票", "消费票", "U01", "接口", "索引", "预期", "确认依据"):
            self.assertIn(field, draft)
