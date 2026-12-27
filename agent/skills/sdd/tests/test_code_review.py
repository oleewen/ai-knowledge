from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StageContract(unittest.TestCase):
    def test_permission_review_cannot_fall_back(self):
        preset = (ROOT / "references/tospec/code-review.md").read_text()
        self.assertIn("](implement.md#风险与验证)", preset)
        self.assertRegex(preset, r"实施者之外[^。]*两个[^。]*上下文")
        self.assertRegex(preset, r"缺[^。]*阻断[^。]*不[^。]*自审")
        for axis in ("工程规范", "行为符合度"):
            self.assertIn(axis, preset)

    def test_candidate_scope(self):
        preset = (ROOT / "references/tospec/code-review.md").read_text()
        for layer in ("暂存", "未暂存", "未跟踪"):
            self.assertIn(layer, preset)
        self.assertIn("contracts/ticket.md#实施依据", preset)
