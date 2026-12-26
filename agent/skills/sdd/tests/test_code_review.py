from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StageContract(unittest.TestCase):
    def test_permission_review_cannot_fall_back(self):
        preset = (ROOT / "references/tospec/code-review.md").read_text()
        self.assertRegex(preset, "高风险变更.*implement.md.*独立上下文")
        self.assertRegex((ROOT / "references/tospec/implement.md").read_text(), "权限.*独立上下文")
        self.assertRegex(preset, "缺.*阻断.*同一上下文")
        self.assertNotIn("无子代理时分两轮", preset)
        self.assertIn("同一上下文", preset)
        for axis in ("工程规范", "行为符合度"):
            self.assertIn(axis, preset)
