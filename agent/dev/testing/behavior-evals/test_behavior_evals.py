import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).parent
PROJECT_ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJECT_ROOT / "agent/dev/tooling/tools"))
from validate_link_reachable import markdown_anchors


class BehaviorEvalSpecTests(unittest.TestCase):
    def test_suite_has_ten_unique_scenarios_and_isolation_contract(self):
        data=json.loads((ROOT/'scenarios.json').read_text())
        self.assertEqual(len(data),10)
        ids=[x['id'] for x in data]
        self.assertEqual(len(ids),len(set(ids)))
        for case in data:
            self.assertTrue(case['prompt'])
            self.assertIn('marker',case)
            self.assertIn('required',case['marker'])
            self.assertTrue(case['skill'])
            self.assertIn('expected_status',case)
            path, sep, anchor = case['entry'].partition('#')
            entry = PROJECT_ROOT / path
            self.assertTrue(entry.is_file(), case['entry'])
            if sep:
                self.assertIn(anchor, markdown_anchors(entry.read_text(encoding="utf-8")), case['entry'])

if __name__=='__main__': unittest.main()
