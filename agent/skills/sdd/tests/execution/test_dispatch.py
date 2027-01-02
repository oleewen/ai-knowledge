import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Dispatch(unittest.TestCase):
    def dispatch(self, code=0, **data):
        payload = dict(ready=[], active=[], candidates={})
        payload.update(data)
        return self.run_cli(json.dumps(payload), code)

    def run_cli(self, raw, code):
        result = subprocess.run([sys.executable, "-B", ROOT / "scripts/sdd.py", "dispatch"],
                                input=raw, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def test_legacy_resource_names_match_exactly(self):
        for version in ({}, {"resource_version": 1}):
            result = self.dispatch(**version, ready=["01", "02", "03"],
                                   active=["path:/a"], candidates={
                                       "01": ["path:/a/b"], "02": ["path:/a"],
                                       "03": ["sdd:v2:exclusive"]})
            self.assertEqual(result["batch"], ["01", "03"])

    def test_documented_example(self):
        refs = ROOT / "references"
        for page in ("commands.md", "contracts/execution.md"):
            source = refs / page
            section = source.read_text().split("## 批次建议\n", 1)[1]
            link = re.search(r"\(([^)]+)#批次建议\)", section)
            self.assertIsNotNone(link, page)
            target = source.parent / link[1]
            self.assertEqual(target, refs / "contracts/scheduling.md")
        commands = target.read_text().split("## 批次建议\n", 1)[1]
        examples = re.findall(r"```json\s+(.+?)\s*```", commands, re.S)
        raw, = [example for example in examples if example.startswith("{")]
        self.assertEqual(self.run_cli(raw, 0)["batch"], ["01"])

    def test_invalid_input_returns_json_without_dispatch(self):
        for raw in ("{", "{}", "null"):
            with self.subTest(raw=raw):
                result = self.run_cli(raw, 1)
                self.assertTrue(result["error"])
                self.assertEqual(result["batch"], [])

    def test_closed_input_schema(self):
        for field in ("available", "unexpected"):
            result = self.dispatch(1, ready=["01"], candidates={"01": ["tree"]}, **{field: []})
            self.assertEqual(result["batch"], [])
            self.assertIn(field, result["error"])
        result = self.run_cli('{"ready":[],"ready":[],"active":[],"candidates":{}}', 1)
        self.assertIn("ready", result["error"])
        self.assertEqual(result["batch"], [])

    def test_malformed_resources_block_whole_batch(self):
        for bad in ("db", [], [""], ["  "], [1], {}, False):
            with self.subTest(bad=bad):
                result = self.dispatch(1, ready=["01", "02"], candidates={"01": bad, "02": ["db"]})
                self.assertEqual(result["batch"], [])
                self.assertIn("candidates.01", result["error"])

    def test_invalid_fields_are_diagnostic(self):
        for field, value in (("ready", "01"), ("ready", ["01", "01"]), ("active", "db"),
                             ("candidates", []), ("serial_safe", 1)):
            result = self.dispatch(1, **{field: value})
            self.assertEqual(result["batch"], [])
            self.assertIn(field, result["error"])
        self.assertIn("01", self.dispatch(1, ready=["01"], serial_safe=True)["error"])

    def test_workspace_file_and_test_database_each_exclude_peers(self):
        tasks = {"01": ["tree1", "file", "db"], "02": ["tree1"],
                 "03": ["tree2", "file"], "04": ["tree3", "db"], "05": ["tree4"]}
        result = self.dispatch(ready=list(tasks), candidates=tasks)
        self.assertEqual(result["batch"], ["01", "05"])

    def test_resource_and_isolation(self):
        tasks = {"01": ["tree1", "db"], "02": ["tree2", "db"], "03": ["tree3"]}
        data = dict(ready=list(tasks), candidates=tasks)
        self.assertEqual(self.dispatch(**data)["batch"], ["01", "03"])
        self.assertEqual(self.dispatch(**data, active=["db"])["batch"], ["03"])
        tasks["01"] = None
        self.assertEqual(self.dispatch(**data, serial_safe=True)["batch"], ["01"])
        self.assertEqual(self.dispatch(**data, active=["tree3"], serial_safe=True)["batch"], [])
        self.assertIn("error", self.dispatch(1, **data))

    def test_duplicate_resource_declarations(self):
        raw = '{"ready":["1"],"active":[],"candidates":{"1":[],"1":["a"]}}'
        result = self.run_cli(raw, 1)
        self.assertEqual(result["batch"], [])
        self.assertIn("1", result["error"])
