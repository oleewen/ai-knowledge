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
        return self.run_cli(json.dumps(payload), code)

    def run_cli(self, raw, code):
        result = subprocess.run([sys.executable, "-B", ROOT / "scripts/dispatch.py"],
                                input=raw, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def test_invalid_input_returns_json_without_dispatch(self):
        for raw in ("{", "{}", "null"):
            with self.subTest(raw=raw):
                result = self.run_cli(raw, 1)
                self.assertTrue(result["error"])
                self.assertEqual(result["batch"], [])

    def test_missing_before_claim(self):
        result = self.dispatch(1, available=["implement-spec"])
        self.assertEqual(result["missing"], ["implement", "tdd", "code-review"])
        self.assertIn("agent-install", result["error"])
        self.assertEqual(result["batch"], [])

    def test_available_requires_exact_skill_names_in_a_string_array(self):
        data = dict(ready=["01"], candidates={"01": ["tree1"]})
        partial = ["implement-spec", "tdd", "code-review"]
        full = partial + ["implement"]
        self.assertEqual(self.dispatch(available=full, **data)["batch"], ["01"])
        missing = self.dispatch(1, available=partial, **data)
        self.assertEqual(missing["missing"], ["implement"])
        self.assertEqual(missing["batch"], [])
        for value in (" ".join(partial), dict.fromkeys(full), full + [1], None, False, 42):
            with self.subTest(available=value):
                result = self.dispatch(1, available=value, **data)
                self.assertIn("available", result["error"])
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
