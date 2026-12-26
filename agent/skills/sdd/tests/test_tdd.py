import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StageContract(unittest.TestCase):
    def test_red_before_fix(self):
        preset = (ROOT / "references/tospec/tdd.md").read_text()
        self.assertIn("未见目标行为失败前不改实现", preset)
        self.assertIn("原输入", preset)
        self.assertIn("正数", preset)

    def test_threshold_regression(self):
        case = json.loads((ROOT / "evals/tdd.json").read_text())
        self.assertFalse(notify(20, threshold=30))
        for minutes, expected in case["examples"]:
            with self.subTest(minutes=minutes):
                self.assertEqual(notify(minutes), expected)


def notify(minutes, *, threshold=20):
    return minutes >= threshold


if __name__ == "__main__":
    unittest.main()
