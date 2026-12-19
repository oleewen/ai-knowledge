"""Verify each collaboration package's published contract against its local cases."""
import json
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2] / "modules/core/collaboration"


class CollaborationContracts(unittest.TestCase):
    def test_published_contracts(self):
        manifests = sorted(ROOT.glob("*/*/manifest.yaml"))
        self.assertEqual(len(manifests), 9)
        for path in manifests:
            with self.subTest(package=path.parent.relative_to(ROOT)):
                manifest = yaml.safe_load(path.read_text())
                exported = manifest["exports"]["contract"]
                self.assertIn(exported, manifest["distribution"]["include"])
                self.assertIn("tests", manifest["distribution"]["dev"])
                contract = (path.parent / exported).read_text()
                cases = json.loads((path.parent / "tests/contract-cases.json").read_text())
                self.assertTrue(cases)
                for requirement in cases:
                    self.assertIn(requirement, contract)
