from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class StageContract(unittest.TestCase):
    def test_permission_review_cannot_fall_back(self):
        preset = (ROOT / "references/capabilities/review.md").read_text()
        self.assertIn("## 风险与验证", preset)
        self.assertRegex(preset, r"两个[^。]*互相隔离的非实施上下文")
        self.assertRegex(preset, r"缺[^。]*暂停[^。]*不能以自审抵扣")
        for axis in ("工程规范", "行为符合度"):
            self.assertIn(axis, preset)

    def test_candidate_scope(self):
        preset = (ROOT / "references/capabilities/review.md").read_text()
        for layer in ("暂存", "未暂存", "未跟踪"):
            self.assertIn(layer, preset)
        self.assertIn("contracts/ticket.md#实施依据", preset)

    def test_counterexamples_follow_the_same_decision_and_input(self):
        preset = (ROOT / "references/capabilities/review.md").read_text()
        self.assertRegex(preset, r"同一候选[^。]*共享同一判断[^。]*入口")
        self.assertRegex(preset, r"同一输入[^。]*首轮候选")
        for outcome in ("首轮遗漏", "修复引入", "无法核实"):
            self.assertIn(outcome, preset)

    def test_review_cost_requires_explicit_retrospective(self):
        preset = (ROOT / "references/capabilities/review.md").read_text()
        self.assertIn("process_improvement", preset)
        self.assertRegex(preset, r"/sdd /retro[^。]*首轮[^。]*返工[^。]*复审")
        self.assertRegex(preset, r"轮次减少[^。]*不能[^。]*收益")
