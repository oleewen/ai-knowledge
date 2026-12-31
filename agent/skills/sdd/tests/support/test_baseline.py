"""Run explicitly, outside the historical discovery set."""
import json
from pathlib import Path
import unittest


class HistoricalBaseline(unittest.TestCase):
    def test_inventory(self):
        data = json.loads(Path(__file__).with_name("baseline.json").read_text())
        self.assertEqual(len(data["tests"]), 246)
        self.assertEqual(len(set(data["tests"])), 246)
        self.assertEqual(len(data["release"]), 3)
        self.assertEqual(len(data["upstream"]), 1)
        self.assertEqual(len(data["native"]), 7)
        self.assertEqual({p["name"] for p in data["lock"]["packages"]},
                         {"sdd", "core/foundation/common/markdown"})
        self.assertEqual([case["exit"] for case in data["status"]], [0, 1, 2])
        self.assertEqual(data["status"][0]["output"]["ready"], ["01"])
