import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class StageContract(unittest.TestCase):
    def test_red_before_fix(self):
        preset = (ROOT / "references/tospec/tdd.md").read_text()
        self.assertRegex(preset, r"失败[^。]*目标行为")
        self.assertRegex(preset, r"原输入[^。]*复验")
        self.assertRegex(preset, r"(?:不|禁止)[^。]*放宽断言")
        self.assertIn("contracts/ticket.md#实施依据", preset)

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
