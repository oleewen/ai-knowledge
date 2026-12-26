import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class Implement(unittest.TestCase):
    def test_explicit_entry(self):
        manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        self.assertEqual(set(manifest["dependencies"]), {"core/engineering/sdd"})
        entry = (ROOT / manifest["exports"]["entry"]).read_text()
        meta = yaml.safe_load(entry.split("---", 2)[1])
        self.assertEqual(meta["name"], "implement")
        self.assertTrue(meta["disable-model-invocation"])
        client = yaml.safe_load((ROOT / "agents/openai.yaml").read_text())
        self.assertFalse(client["policy"]["allow_implicit_invocation"])
        for name in ("workflow", "gates", "gotchas"):
            path = f"references/{name}.md"
            self.assertIn(f"]({path})", entry)
            self.assertTrue((ROOT / path).is_file())

    def test_routing(self):
        samples = json.loads((ROOT / "evals/routing.json").read_text())["samples"]
        self.assertEqual({s["kind"]: s["expect"] for s in samples}, {
            "nameless": "implement", "adjacent": "implement-spec",
            "ambiguous": "clarify", "revoke": "stop",
        })
