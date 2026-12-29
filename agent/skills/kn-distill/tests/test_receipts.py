"""System review of application evidence through the public CLIs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[2]


class Receipts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app, self.system = [Path(tmp.name) / name for name in ("app", "system")]
        for root in (self.app, self.system):
            subprocess.run(["git", "init", "-q", root], check=True)
        (self.system / ".docsconfig").write_text(
            f"KNOWLEDGE_TYPE=system\nAGENT_ROOT={self.system.parent}\nAGENT_DIR=system\n")
        (self.system / "configs").write_text(f"WORK_SPACE={self.system.parent}\n")
        (self.system / "knowledge-links.yaml").write_text(
            "links:\n  - type: meta\n    repository: meta.git\n    path: meta\n    dir: system\n"
            "  - type: child\n    repository: app.git\n    path: ${WORK_SPACE}/app\n    name: orders\n")
        self.buffer = self.system / "overview.md"
        self.buffer.write_text("| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n| old | keep |  |\n")
        self.receipt = self.app / "receipt.json"
        self.row = dict(kind="条款", owner="orders", operation="AS-refund", clause="AC-refund#C03",
                        identity="买家", entry="API-web", environment="主干", version="v2",
                        behavior="提交复核", evidence="Refund.java:42", impact="取消订单", gaps=[])
        self.save()
        self.args = ["--doc", self.system, "--source-layer", "application", "--target-layer",
                     "system", "--receipt", self.receipt, "--overview", self.buffer]

    def save(self, *rows):
        self.receipt.write_text(json.dumps(rows or [self.row], ensure_ascii=False))

    def cli(self, action, *args, cwd=None, archive=False, code=0):
        name = "archive" if archive else "distill"
        script = SKILLS / ("kn-" + name) / "scripts" / (name + ".py")
        result = subprocess.run([sys.executable, "-B", script, action, *args],
                                cwd=cwd or self.system, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        if not code:
            return json.loads(result.stdout)

    def test_rule_by_time_identity_entry_and_version(self):
        rule = self.system / "rule.json"
        rule.write_text(json.dumps(dict(clause="AC-refund#C03", source="SR-1#v2", old=5000, new=3000,
                                        effective="2026-12-01T00:00:00+08:00", identities=["买家", "客服"],
                                        entries=["API-web", "API-agent", "API-message"])))
        current = dict(self.row, amount=4000, at="2026-12-01T00:00:00+08:00", reviewed=True)
        self.save(current,
                  dict(current, environment="生产", version="v1", reviewed=False, behavior="免复核",
                       evidence="部署清单:1"),
                  dict(current, environment="灰度样本", identity="客服", entry="API-agent", evidence="trace:2"),
                  dict(current, at="2026-11-30T15:59:59Z", reviewed=False, behavior="免复核"),
                  dict(current, identity="内部"),
                  dict(current, entry="API-message", matched=False))
        report = self.cli("preview", *self.args, "--rule", rule)
        self.assertEqual([r["result"] for r in report["receipts"]],
                         ["符合", "偏差", "符合", "符合", "不适用", "待核实"])
        self.assertEqual([r.get("threshold") for r in report["receipts"][:4]], [3000, 3000, 3000, 5000])
        self.assertIn("API-message", str(report["gaps"]))
        self.assertIn("SR-1#v2", str(report["receipts"][1]))
        self.assertEqual(len(report["replace_keys"]), 4)

    def test_request_without_consumer_is_not_delivery(self):
        request = dict(self.row, kind="协作", behavior="发送退款请求", evidence="send:123")
        self.save(request)
        pending = self.cli("preview", *self.args)
        self.assertEqual(pending["receipts"][0]["result"], "待核实")
        self.assertIn("消费者", str(pending["gaps"]))
        self.assertFalse(pending["writable"])
        self.cli("apply", *self.args, "--approve", pending["approval"], code=1)
        self.save(dict(request, consumer_evidence="payment:123"),
                  dict(self.row, kind="能力"), dict(self.row, kind="数据"),
                  dict(self.row, kind="偏差", behavior="旧版未复核"),
                  dict(self.row, evidence=""))
        partial = self.cli("preview", *self.args)
        self.assertEqual(len(partial["replace_keys"]), 4)
        self.cli("apply", *self.args, "--approve", partial["approval"])
        self.assertIn("payment:123", self.buffer.read_text())
        self.assertNotIn('"kind": "条款"', self.buffer.read_text())

    def test_approval_pins_both_files_and_replay_does_not_reopen(self):
        def approval():
            return self.cli("preview", *self.args)["approval"]

        token = approval()
        self.save(dict(self.row, evidence="Refund.java:56"))
        self.cli("apply", *self.args, "--approve", token, code=1)
        token = approval()
        self.buffer.write_text(self.buffer.read_text() + "\n人工补充\n")
        self.cli("apply", *self.args, "--approve", token, code=1)
        self.cli("apply", *self.args, "--approve", approval())
        before = self.buffer.read_bytes()
        self.assertFalse(self.cli("apply", *self.args, "--approve", approval())["writes"])
        self.assertEqual(self.buffer.read_bytes(), before)
        self.assertIn("人工补充", self.buffer.read_text())

    def test_reject_foreign_source_target_and_unapproved_write(self):
        before = self.buffer.read_bytes()
        self.cli("apply", *self.args, code=1)
        foreign = self.app.parent / "foreign.json"
        foreign.write_bytes(self.receipt.read_bytes())
        self.cli("preview", *self.args, "--receipt", foreign, code=1)
        external = self.app / "overview.md"
        external.write_bytes(before)
        self.cli("preview", *self.args, "--overview", external, code=1)
        self.save(dict(self.row, owner="other"))
        self.cli("preview", *self.args, code=1)
        self.assertEqual(self.buffer.read_bytes(), before)
        self.assertEqual(external.read_bytes(), before)

    def test_empty_rule_cannot_bypass_review(self):
        rule = self.system / "rule.json"
        rule.write_text("{}")
        self.cli("preview", *self.args, "--rule", rule, code=1)

    def test_only_system_can_accept_and_archive(self):
        self.buffer.write_text("| 主标题 | 副标题 | 待归档 |\n| --- | --- | --- |\n"
                               "| 支付 | [退款](refund.md#refund) | [A] keep |\n")
        chapter = self.system / "refund.md"
        chapter.write_text("## refund\n")
        for cmd in (["config", "user.name", "Test"], ["config", "user.email", "test@example.org"],
                    ["add", "refund.md", "overview.md"], ["commit", "-qm", "base"]):
            subprocess.run(["git", *cmd], cwd=self.system, check=True)
        before = self.buffer.read_bytes()
        args = [*self.args, "--target", "refund.md#refund"]
        preview = self.cli("preview", *args)
        approved = [*args, "--approve", preview["approval"]]
        self.cli("apply", *approved, cwd=self.app, code=1)
        self.assertEqual(self.buffer.read_bytes(), before)
        self.cli("apply", *approved)
        entry = self.buffer.read_text().split("<br>")[1].split("|")[0].strip()
        self.assertIn("AC-refund#C03", entry)
        content = "## refund\n" + entry[4:]
        flags = ["--root", self.system, "--authorized", "--governance-pass", "--basis", "Refund.java:42"]
        plan = self.cli("prepare", *flags, "--chapter", chapter.name, "--anchor", "refund",
                        "--content", content, "--overview", self.buffer, "--entry", entry, archive=True)
        self.assertEqual(chapter.read_text(), "## refund\n")
        self.cli("apply", *flags, "--approve", plan["approval"], "--plan-id", plan["plan_id"],
                 "--chapter-accepted", archive=True)
        self.assertEqual(chapter.read_text(), content)
        self.assertEqual(self.buffer.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
