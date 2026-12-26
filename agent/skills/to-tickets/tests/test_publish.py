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

    def test_reject_invalid_criterion_before_publication(self):
        ticket = dict(id="01", slug="cancel", title="取消", type="task",
                      blocked_by=[], outcome="订单取消", verification="查询状态",
                      criteria=["状态已更新"])
        for value in [" \t　", None, "a\nb", "a\rb", "a\r\nb", "\na", "a\n",
                      "a\u0085b", "a\u2028b", "a\u2029b", "a\n- [ ] b"]:
            for args in [(), ("--approved",)]:
                with self.subTest(value=value, args=args):
                    bad = dict(ticket, id="02", slug="audit", criteria=["记录原因", value])
                    result = self.run_plan([ticket, bad], *args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertRegex(result.stderr, "02.*第 2 项.*非空单行")
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(list(self.feature.iterdir()), [])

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

    def test_published_criteria_reach_acceptance(self):
        sys.path.insert(0, str(SKILL.parents[1] / "modules/core/engineering/sdd"))
        self.addCleanup(sys.path.pop, 0)
        from tools.acceptance import acceptance_errors, requirements_digest

        ticket = dict(id="01", slug="cancel", title="取消", type="task",
                      blocked_by=[], outcome="订单取消", verification="查询状态",
                      criteria=["返回 204", "\t状态已取消"])
        result = self.run_plan([ticket], "--approved")
        self.assertEqual(result.returncode, 0, result.stderr)
        path = self.feature / "issues/01-cancel.md"
        body = path.read_text().split("## Evidence")[0]
        self.assertIn("- [ ] 返回 204\n- [ ] 状态已取消", body)
        context = dict(version="abc", dirty="clean", environment="local", commands="test")
        record = dict(**context, requirements=requirements_digest(self.feature, "01"),
                      inputs="订单 7", results=["204", "已取消"], limitations="无",
                      verdict="pass", baseline={}, failures={}, exceptions={})
        path.write_text(body.replace("[ ]", "[x]") + "## Evidence\n```yaml\n"
                        + json.dumps(record) + "\n```\n")
        self.assertEqual(acceptance_errors(self.feature, "01", context=context), [])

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
