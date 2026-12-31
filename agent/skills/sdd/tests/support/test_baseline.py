"""Verify historical inputs separately from release and upstream cases."""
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

    def test_discovery_preserves_every_historical_case(self):
        support = Path(__file__).resolve().parent
        original = json.loads((support / "baseline.json").read_text())["tests"]
        mapping = json.loads((support / "test_ids.json").read_text())
        self.assertCountEqual(mapping, original)
        self.assertEqual(len(set(mapping.values())), len(original))

        def ids(suite):
            for case in suite:
                if isinstance(case, unittest.TestSuite):
                    yield from ids(case)
                else:
                    yield case.id()

        loader = unittest.TestLoader()
        discovered = list(ids(loader.discover(str(support.parent))))
        self.assertFalse(loader.errors)
        self.assertEqual(len(set(discovered)), len(discovered))
        self.assertFalse(set(mapping.values()) - set(discovered))
