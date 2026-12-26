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
