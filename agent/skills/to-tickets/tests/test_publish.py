import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]


class Replay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.feature = Path(tmp.name) / "feature-orders"
        self.feature.mkdir()

    def run_plan(self, tickets, *args):
        return subprocess.run(
            [sys.executable, "-B", str(SKILL / "scripts/publish.py"),
             str(self.feature), *args],
            input=json.dumps(tickets), text=True, capture_output=True)

    def test_plain(self):
        ticket = dict(id="01", slug="cancel", title="取消订单", type="task",
                      blocked_by=[], outcome="客户能取消待付款订单",
                      criteria=["B1 已确认 DELETE /orders/7 返回 204"],
                      verification="查询订单状态为已取消")
        for title in ["取消订单", "取消待付款订单"]:
            ticket["title"] = title
            preview = self.run_plan([ticket])
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertIn(title, preview.stdout)
            self.assertEqual(list(self.feature.iterdir()), [])
        result = self.run_plan([ticket], "--approved")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["ready"], ["01"])
        path = self.feature / "issues/01-cancel.md"
        self.assertIn("DELETE /orders/7", path.read_text())
        self.assertFalse((self.feature / "plan.md").exists())

    def test_sdx_increment(self):
        source = "FSD-7 v2 §3 禁止已发货取消"
        rule = dict(id="03", slug="rule", title="拒绝取消", type="task",
                    blocked_by=[], outcome=source + "，规则唯一责任人为 03",
                    criteria=["B2 DELETE /orders/8 返回 409"],
                    verification="已发货订单保持原状")
        verify = dict(rule, id="04", slug="audit", title="核验审计联动",
                      type="verification", blocked_by=["03"],
                      outcome=source + "，审计保留拒绝原因",
                      criteria=["B3 GET /audit 可查拒绝原因"],
                      verification="核对订单号和拒绝原因")
        invalid = self.run_plan([verify], "--approved")
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(list(self.feature.iterdir()), [])
        self.assertEqual(self.run_plan([rule], "--approved").returncode, 0)
        old = self.feature / "issues/03-rule.md"
        before = old.read_bytes()
        self.assertIn(source, before.decode())
        preview = self.run_plan([verify])
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn(source, preview.stdout)
        self.assertEqual(list(old.parent.iterdir()), [old])
        result = self.run_plan([verify], "--approved")
        self.assertEqual(result.returncode, 0, result.stderr)
        graph = json.loads(result.stdout)
        self.assertEqual(graph["dependencies"], {"03": [], "04": ["03"]})
        self.assertEqual(graph["waiting"], {"04": ["03"]})
        self.assertEqual(before, old.read_bytes())
        self.assertIn("GET /audit", (old.parent / "04-audit.md").read_text())
        self.assertNotEqual(self.run_plan([dict(rule, slug="other")], "--approved").returncode, 0)
        self.assertFalse((old.parent / "03-other.md").exists())
