import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class SkillContract(unittest.TestCase):
    def test_routing(self):
        samples = json.loads((ROOT / "evals/routing.json").read_text())["samples"]
        routes = {row["kind"]: row["expect"] for row in samples}
        self.assertEqual(routes["nameless"], ROOT.name)
        self.assertEqual(routes["adjacent"], "tdd")
        self.assertEqual(routes["ambiguous"], "clarify")
        self.assertEqual(routes["revoke"], "stop")

    def test_installed_entry(self):
        manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        self.assertEqual(manifest["name"], ROOT.name)
        self.assertEqual(manifest["dependencies"], {})
        entry = (ROOT / manifest["exports"]["entry"]).read_text()
        metadata = yaml.safe_load(entry.split("---", 2)[1])
        self.assertEqual(metadata["name"], ROOT.name)
        self.assertFalse(metadata.get("disable-model-invocation", False))
        for name in ("workflow", "gates", "gotchas"):
            path = f"references/{name}.md"
            self.assertIn(f"]({path})", entry)
            self.assertTrue((ROOT / path).is_file())


if __name__ == "__main__":
    unittest.main()
