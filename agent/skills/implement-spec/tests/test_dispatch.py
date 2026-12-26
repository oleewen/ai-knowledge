import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Dispatch(unittest.TestCase):
    def dispatch(self, code=0, **data):
        payload = dict(available=["implement-spec", "implement", "tdd", "code-review"],
                       ready=[], active=[], candidates={})
        payload.update(data)
        result = subprocess.run([sys.executable, "-B", ROOT / "scripts/dispatch.py"],
                                input=json.dumps(payload), text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def test_missing_before_claim(self):
        result = self.dispatch(1, available=["implement-spec"])
        self.assertEqual(result["missing"], ["implement", "tdd", "code-review"])
        self.assertIn("agent-install", result["error"])
        self.assertEqual(result["batch"], [])

    def test_resource_and_isolation(self):
        tasks = {"01": ["tree1", "db"], "02": ["tree2", "db"], "03": ["tree3"]}
        data = dict(ready=list(tasks), candidates=tasks)
        self.assertEqual(self.dispatch(**data)["batch"], ["01", "03"])
        self.assertEqual(self.dispatch(**data, active=["db"])["batch"], ["03"])
        tasks["01"] = None
        self.assertEqual(self.dispatch(**data, serial_safe=True)["batch"], ["01"])
        self.assertEqual(self.dispatch(**data, active=["tree3"], serial_safe=True)["batch"], [])
        self.assertIn("error", self.dispatch(1, **data))
