import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]


class Replay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.feature = Path(tmp.name) / "spec-orders"
        self.feature.mkdir()

    def run_plan(self, tickets, *args, feature=None):
        return subprocess.run(
            [sys.executable, "-B", SKILL / "scripts/sdd.py", "publish",
             str(feature or self.feature), *args],
            input=json.dumps(tickets), text=True, capture_output=True)

    def digest(self, tickets, feature=None):
        preview = self.run_plan(tickets, feature=feature)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        return json.loads(preview.stdout)["approval"]

    def publish(self, tickets):
        return self.run_plan(tickets, "--approved", self.digest(tickets))

    def test_documented_example(self):
        commands = (SKILL / "references/commands.md").read_text()
        examples = re.findall(r"```json\s+(.+?)\s*```", commands, re.S)
        raw, = [example for example in examples if example.startswith("[")]
        preview = self.run_plan(json.loads(raw))
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertTrue(json.loads(preview.stdout)["approval"])
        self.assertEqual(list(self.feature.iterdir()), [])

    def test_no_internal_processes_and_fresh_snapshot_after_write(self):
        script = """
import runpy, sys
sys.path.insert(0, sys.argv.pop(1))
from scripts.lib import tickets
parse = tickets.parse_ticket
reads = []
def record(path):
    if str(path.parent.parent) == sys.argv[2]:
        reads.append(path.name)
    return parse(path)
tickets.parse_ticket = record
def audit(event, args):
    if event == "subprocess.Popen":
        raise AssertionError(args[0])
sys.addaudithook(audit)
sys.argv.pop(0)
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    print(sorted(reads))
"""
        self.assertEqual(self.publish([self.migration()]).returncode, 0)
        rows = [dict(self.migration(), id="02", blocked_by=["01"])]
        args = []
        for expected in (["01-switch.md"], ["01-switch.md", "01-switch.md", "02-switch.md"]):
            result = subprocess.run(
                [sys.executable, "-B", "-c", script, SKILL, SKILL / "scripts/sdd.py", "publish",
                 self.feature.resolve(), *args], input=json.dumps(rows), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(result.stdout.splitlines()[-1], str(expected))
            args = ["--approved", json.loads(result.stdout.splitlines()[0])["approval"]]

    def test_preview_binds_target_and_body(self):
        draft = [dict(self.migration(), criteria=["24 小时"])]
        approval = self.digest(draft)
        other = self.feature.parent / "spec-other"
        other.mkdir()
        for target, rows in [(other, draft), (self.feature, [dict(draft[0], criteria=["48 小时"])])]:
            result = self.run_plan(rows, "--approved", approval, feature=target)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("重新预览", result.stdout)
            self.assertFalse((target / "issues").exists())
        self.assertNotEqual(self.run_plan(draft, "--approved").returncode, 0)

    def test_graph_changes_invalidate_but_evidence_does_not(self):
        row = self.migration()
        self.assertEqual(self.publish([row]).returncode, 0)
        next_rows = [dict(row, id="02", blocked_by=["01"])]
        approval = self.digest(next_rows)
        first = self.feature / "issues/01-switch.md"
        body = first.read_text()
        first.write_text(body.replace("1%", "2%"))
        self.assertNotEqual(self.run_plan(next_rows, "--approved", approval).returncode, 0)
        first.write_text(body + "test log\n")
        self.assertEqual(self.run_plan(next_rows, "--approved", approval).returncode, 0)

    def test_status_only_change_is_rechecked_without_reapproval(self):
        row = self.migration()
        self.assertEqual(self.publish([row]).returncode, 0)
        rows = [dict(row, id="02", blocked_by=["01"])]
        approval = self.digest(rows)
        first = self.feature / "issues/01-switch.md"
        first.write_text(first.read_text().replace(
            "status: pending", "status: blocked\nreason: offline\nunblock_when: online"))
        result = self.run_plan(rows, "--approved", approval)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["statuses"]["01"], "blocked")

    def migration(self):
        return dict(id="01", slug="switch", title="迁移切流", type="task", blocked_by=[],
                    outcome="值班工程师切流，发布负责人验收",
                    criteria=["差异清零才切流", "错误率超过 1% 时值班工程师回切旧链路"],
                    verification="对照两端数据和错误率，检查实际流量去向")

    def test_migration_preview_matches_publication(self):
        ticket = self.migration()
        preview = self.run_plan([ticket])
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(list(self.feature.iterdir()), [])
        result = self.publish([ticket])
        self.assertEqual(result.returncode, 0, result.stdout)
        path = self.feature / "issues/01-switch.md"
        self.assertEqual(json.loads(preview.stdout)["files"], {path.name: path.read_text()})
        for condition in ticket["criteria"]:
            self.assertIn("- [ ] " + condition, path.read_text().splitlines())
        self.assertIn(ticket["outcome"], path.read_text())

    def test_publication_races(self):
        for mode in ("collision", "edit", "swap", "swap-conflict", "temp"):
            with self.subTest(mode=mode):
                feature = self.feature.parent / ("spec-" + mode)
                feature.mkdir()
                script = """
import os, runpy, sys
from pathlib import Path
sys.argv.pop(1)
issues = Path(sys.argv[3]) / "issues"
mode = issues.parent.name
link = os.link
def inject(src, dst, **kwargs):
    if dst == "02-switch.md":
        if mode == "spec-collision":
            (issues / dst).write_text("external")
        elif mode.startswith("spec-swap"):
            original = issues.rename(issues.parent / "original")
            issues.mkdir()
            (issues / src).write_text("foreign temp")
            if mode == "spec-swap-conflict":
                (original / dst).write_text("external")
    link(src, dst, **kwargs)
    if dst == "02-switch.md" and mode == "spec-temp":
        (issues / src).unlink()
        (issues / src).write_text("foreign temp")
    if dst == "01-switch.md" and mode == "spec-edit":
        (issues / dst).write_text("external")
os.link = inject
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
"""
                batch = [dict(self.migration(), id=key) for key in ("01", "02", "03")]
                result = subprocess.run(
                    [sys.executable, "-B", "-c", script,
                     SKILL,
                     SKILL / "scripts/sdd.py", "publish", feature, "--approved", self.digest(batch, feature)],
                    input=json.dumps(batch), text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                if mode == "temp":
                    issues = feature / "issues"
                    foreign, = issues.glob(".publish-*")
                    self.assertEqual(foreign.read_text(), "foreign temp")
                    self.assertIn("临时文件被替换", result.stdout)
                    self.assertIn("已写 ['01-switch.md']；待核实 ['02-switch.md']；未写 ['03-switch.md']",
                                  result.stdout)
                    self.assertFalse((issues / "03-switch.md").exists())
                    continue
                if mode.startswith("swap"):
                    original = feature / "original"
                    foreign, = (feature / "issues").iterdir()
                    self.assertEqual(foreign.read_text(), "foreign temp")
                    self.assertEqual(sorted(p.name for p in original.iterdir()),
                                     ["01-switch.md", "02-switch.md"])
                    second = (original / "02-switch.md").read_text()
                    if mode == "swap":
                        self.assertIn("差异清零", second)
                        report = "待核实 ['02-switch.md']；未写 ['03-switch.md']"
                    else:
                        self.assertEqual(second, "external")
                        report = "待核实 []；未写 ['02-switch.md', '03-switch.md']"
                    self.assertIn("已写 ['01-switch.md']；" + report, result.stdout)
                    continue
                self.assertRegex(result.stdout, "已写.*01-switch.md.*02-switch.md.*03-switch.md")
                issues = feature / "issues"
                first, second = issues / "01-switch.md", issues / "02-switch.md"
                if mode == "collision":
                    self.assertIn("差异清零", first.read_text())
                    self.assertEqual(second.read_text(), "external")
                    self.assertIn("未写 ['02-switch.md', '03-switch.md']", result.stdout)
                else:
                    self.assertIn("待核实 ['01-switch.md']；未写 ['02-switch.md', '03-switch.md']", result.stdout)
                    self.assertEqual(first.read_text(), "external")
                    self.assertFalse(second.exists())
                self.assertFalse((issues / "03-switch.md").exists())

    def test_execution_change_before_lock_prevents_publication(self):
        script = """
import runpy, sys
sys.path.insert(0, sys.argv.pop(1))
from scripts.lib import ownership
lock = ownership.locked
def inject(feature):
    (feature / 'execution.yaml').write_text('other: {format_version: 999}')
    return lock(feature)
ownership.locked = inject
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", script, SKILL,
             SKILL / "scripts/sdd.py", "publish", self.feature, "--approved", self.digest([self.migration()])],
            input=json.dumps([self.migration()]), text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.feature.glob("issues/*.md")), [])

    def test_unknown_fields_abort_batch(self):
        ticket = self.migration()
        bad = dict(ticket, id="02", rollback="切回", format_version=2)
        for args in [(), ("--approved", "invalid")]:
            result = self.run_plan([ticket, bad], *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("rollback", result.stdout)
            self.assertIn("format_version", result.stdout)
            self.assertFalse(json.loads(result.stdout)["ok"])
            self.assertEqual(list(self.feature.iterdir()), [])

    def test_reject_invalid_criterion_before_publication(self):
        ticket = dict(id="01", slug="cancel", title="取消", type="task",
                      blocked_by=[], outcome="订单取消", verification="查询状态",
                      criteria=["状态已更新"])
        for value in [" \t　", None, "a\nb", "a\rb", "a\r\nb", "\na", "a\n",
                      "a\u0085b", "a\u2028b", "a\u2029b", "a\n- [ ] b"]:
            for args in [(), ("--approved", "invalid")]:
                with self.subTest(value=value, args=args):
                    bad = dict(ticket, id="02", slug="audit", criteria=["记录原因", value])
                    result = self.run_plan([ticket, bad], *args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertRegex(result.stdout, "02.*第 2 项.*非空单行")
                    self.assertFalse(json.loads(result.stdout)["ok"])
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
        result = self.publish([ticket])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["ready"], ["01"])
        path = self.feature / "issues/01-cancel.md"
        self.assertIn("format_version: 1\n", path.read_text())
        self.assertIn("DELETE /orders/7", path.read_text())
        self.assertFalse((self.feature / "plan.md").exists())

    def test_published_criteria_reach_acceptance(self):
        sys.path.insert(0, str(SKILL))
        self.addCleanup(sys.path.pop, 0)
        from scripts.api import acceptance_errors, requirements_digest

        ticket = dict(id="01", slug="cancel", title="取消", type="task",
                      blocked_by=[], outcome="订单取消", verification="查询状态",
                      criteria=["返回 204", "\t状态已取消"])
        result = self.publish([ticket])
        self.assertEqual(result.returncode, 0, result.stdout)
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
        invalid = self.run_plan([verify], "--approved", "invalid")
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(list(self.feature.iterdir()), [])
        self.assertEqual(self.publish([rule]).returncode, 0)
        old = self.feature / "issues/03-rule.md"
        before = old.read_bytes()
        self.assertIn(source, before.decode())
        preview = self.run_plan([verify])
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn(source, preview.stdout)
        self.assertEqual(list(old.parent.iterdir()), [old])
        result = self.publish([verify])
        self.assertEqual(result.returncode, 0, result.stdout)
        graph = json.loads(result.stdout)
        self.assertEqual(graph["dependencies"], {"03": [], "04": ["03"]})
        self.assertEqual(graph["waiting"], {"04": ["03"]})
        self.assertEqual(before, old.read_bytes())
        self.assertIn("GET /audit", (old.parent / "04-audit.md").read_text())
        self.assertNotEqual(self.run_plan([dict(rule, slug="other")], "--approved", "invalid").returncode, 0)
        self.assertFalse((old.parent / "03-other.md").exists())

    def test_new_target_can_be_previewed_before_creation(self):
        self.feature = self.feature.parent / "spec-fresh"
        rows = [self.migration()]
        approval = self.digest(rows)
        self.assertFalse(self.feature.exists())
        self.feature.mkdir()
        self.assertEqual(self.run_plan(rows, "--approved", approval).returncode, 0)

    def test_parent_link_switch_cannot_redirect_publication(self):
        root = self.feature.parent
        link = root / "link"
        link.symlink_to(root)
        other = root / "other"
        redirected = other / self.feature.name
        redirected.mkdir(parents=True)
        target = link / self.feature.name
        batch = [self.migration()]
        script = """
import runpy, sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
from scripts.lib import ownership
lock = ownership.locked
def redirect(feature):
    link = Path(sys.argv[2]).parent
    link.unlink()
    link.symlink_to(link.parent / 'other')
    return lock(feature)
ownership.locked = redirect
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", script, SKILL, SKILL / "scripts/sdd.py", "publish",
             target, "--approved", self.digest(batch, target)],
            input=json.dumps(batch), text=True, capture_output=True)
        self.assertFalse((redirected / "issues").exists())
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.feature / "issues/01-switch.md").exists())

    def unified(self, data, *args):
        return subprocess.run(
            [sys.executable, "-B", SKILL / "scripts/sdd.py", "publish", self.feature, *args],
            input=json.dumps(data), text=True, capture_output=True)

    def test_plain_approval_binds_spec_bytes(self):
        rows = [self.migration()]
        spec = self.feature / "spec.md"
        spec.write_bytes(b"v1")
        approval = self.digest(rows)
        spec.write_bytes(b"v2")
        refused = self.unified(rows, "--approved", approval)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("批准摘要不匹配", refused.stdout)
        self.assertFalse((self.feature / "issues").exists())
        updated = self.digest(rows)
        self.assertNotEqual(updated, approval)
        self.assertTrue(json.loads(self.unified(rows, "--approved", updated).stdout)["written"])

    def test_unified_plain_publication_reuses_legacy_approval(self):
        rows = [self.migration()]
        legacy = subprocess.check_output(
            [sys.executable, "-B", SKILL / "scripts/publish.py", self.feature],
            input=json.dumps(rows), text=True)
        approval = legacy.splitlines()[0].removeprefix("approval: ")
        preview = self.unified(rows)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["approval"], approval)
        self.assertFalse((self.feature / "issues").exists())
        applied = json.loads(self.unified(rows, "--approved", approval).stdout)
        self.assertEqual(applied["approval"], approval)
        self.assertEqual(applied["ready"], ["01"])

    def plan(self):
        rows = []
        for key in ("01", "02"):
            rows.append(dict(self.migration(), id=key, blocked_by=["01"] if key == "02" else [],
                             snapshot=dict(unit="U" + key, source="退款方案", version="v1",
                                           requirement="B" + key + " 原路退款", design="订单号必填",
                                           shared={"C01 v1": "金额以分计"})))
        return dict(tickets=rows, units={"U01": ["01", []], "U02": ["02", ["01"]]},
                    confirmed=["U01", "U02"])

    def test_design_survives_hidden_plan_and_evidence(self):
        from scripts.api import requirements_digest
        from scripts.lib.tickets import parse_ticket

        data = self.plan()
        design = self.feature / "design.md"
        design.write_text("退款方案")
        preview = json.loads(self.unified(data).stdout)
        self.assertTrue(preview["ok"], preview)
        applied = json.loads(self.unified(data, "--approved", preview["approval"]).stdout)
        self.assertEqual(applied["approval"], preview["approval"])
        design.rename(self.feature / "hidden")
        for row in data["tickets"]:
            path = self.feature / "issues" / (row["id"] + "-switch.md")
            self.assertEqual(path.read_text(), preview["files"][path.name])
            ticket = parse_ticket(path)
            self.assertEqual(ticket.snapshot, row["snapshot"])
            self.assertEqual(ticket.header["blocked_by"], row["blocked_by"])
            before = requirements_digest(self.feature, row["id"])
            path.write_text(path.read_text() + "\n验收通过\n")
            self.assertEqual(requirements_digest(self.feature, row["id"]), before)

    def test_only_complete_consistent_scope_can_publish(self):
        data = self.plan()
        partial = dict(data, confirmed=["U01"])
        preview = json.loads(self.unified(partial).stdout)
        self.assertTrue(preview["ok"])
        self.assertFalse(preview["publishable"])
        self.assertNotEqual(self.unified(partial, "--approved", preview["approval"]).returncode, 0)
        for invalid in (data["tickets"], dict(data, units={"U01": ["01", []]}),
                        dict(data, confirmed=["U01", "U03"])):
            self.assertNotEqual(self.unified(invalid).returncode, 0)
        data["tickets"][1]["blocked_by"] = []
        self.assertNotEqual(self.unified(data).returncode, 0)
        data = self.plan()
        data["tickets"][1]["snapshot"]["shared"]["C01 v1"] = "金额以元计"
        self.assertNotEqual(self.unified(data).returncode, 0)
        self.assertFalse((self.feature / "issues").exists())

    def test_design_input_changes_require_new_approval(self):
        data = self.plan()
        design = self.feature / "design.md"
        design.write_text("订单号必填")
        original = json.loads(self.unified(data).stdout)
        approval = original["approval"]
        for field in ("design", "requirement", "version", "shared"):
            changed = self.plan()
            changed["tickets"][1]["snapshot"][field] = (
                {"C02 v1": "幂等"} if field == "shared" else "修订")
            preview = json.loads(self.unified(changed).stdout)
            self.assertEqual(original["files"]["01-switch.md"], preview["files"]["01-switch.md"])
            self.assertNotEqual(preview["approval"], approval)
            self.assertNotEqual(self.unified(changed, "--approved", approval).returncode, 0)
        design.write_text("订单号选填")
        self.assertNotEqual(self.unified(data, "--approved", approval).returncode, 0)
        self.assertFalse((self.feature / "issues").exists())

    def test_shared_version_conflict_and_damaged_snapshot(self):
        from scripts.lib.tickets import parse_ticket

        data = self.plan()
        data["tickets"][1]["snapshot"]["shared"] = {"C01 v2": "金额以分计"}
        self.assertNotEqual(self.unified(data).returncode, 0)
        data = self.plan()
        preview = json.loads(self.unified(data).stdout)
        self.assertEqual(self.unified(data, "--approved", preview["approval"]).returncode, 0)
        path = self.feature / "issues/01-switch.md"
        text = path.read_text()
        for damaged in (text.replace("订单号必填", "订单号选填"),
                        re.sub(r"(?m)^SDD-Snapshot-v1 .*", "", text)):
            path.write_text(damaged)
            with self.assertRaises(ValueError):
                parse_ticket(path)
