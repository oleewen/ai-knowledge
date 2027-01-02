import json
import os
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

    def run_plan(self, tickets, *args, feature=None, token=""):
        return subprocess.run(
            [sys.executable, "-B", SKILL / "scripts/sdd.py", "publish",
             str(feature or self.feature), *args], env=dict(os.environ, SDD_TOKEN=token),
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

    def test_unified_plain_publication_reuses_preview_approval(self):
        rows = [self.migration()]
        approval = json.loads(self.unified(rows).stdout)["approval"]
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

    def test_snapshot_heading_in_legacy_outcome(self):
        from scripts.lib.tickets import parse_ticket

        data = self.plan()
        preview = json.loads(self.unified(data).stdout)
        path = self.feature / "01-switch.md"
        text = preview["files"][path.name]
        for heading in ("SDD 设计快照 v2", "SDD 设计快照 v9"):
            with self.subTest(heading=heading):
                path.write_text(text.replace("## Outcome", f"## Outcome\n\n### {heading}"))
                with self.assertRaises(ValueError):
                    parse_ticket(path)
        for heading in ("SDD 设计快照说明", "SDD 设计快照 view", "SDD 设计快照", "SDD 设计快照 v2 说明"):
            with self.subTest(heading=heading):
                path.write_text(text.replace("## Outcome", f"## Outcome\n\n### {heading}"))
                self.assertEqual(parse_ticket(path).snapshot, data["tickets"][0]["snapshot"])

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

    def business(self):
        behaviors = {"申请": ["状态机", "幂等"], "审核": ["状态机"]}
        base = dict(source="退款", version="v3", shared={"C01": "v2"})
        rows = []
        for index, (name, refs) in enumerate(behaviors.items(), 1):
            body = (f"### 目标\n退款{name}\n### 需求\n核对订单\n### 接口变化\n无 → 订单号必填\n"
                    "### 数据变化\n无 → 状态字段\n### 共享约束\nC01 v2 仅待审可通过\n"
                    "### 前置\n无\n### 验证预期\n缺订单号返回 400\n"
                    "```md\n### 需求\nSDD-Snapshot-v9 示例\n```")
            if index == 1:
                body += "\n重复申请按订单号幂等"
            rows.append(dict(self.migration(), id=str(index), title=name, outcome=body,
                             snapshot=dict(base, shared=base["shared"].copy(), behaviors={name: refs.copy()})))
        return dict(batch_version=2, tickets=rows, confirmed=dict(base, behaviors=behaviors))

    def test_business_rejects_same_revision_conflict(self):
        batch = self.business()
        row = batch["tickets"][1]
        row["outcome"] = row["outcome"].replace("仅待审可通过", "待审不可通过")
        result = self.run_plan(batch)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("C01", result.stdout)
        self.assertFalse((self.feature / "issues").exists())

    def test_business_preview_and_readback(self):
        from scripts.lib.tickets import parse_ticket

        batch = self.business()
        result = self.run_plan(batch)
        self.assertEqual(result.returncode, 0, result.stdout)
        preview = json.loads(result.stdout)
        self.assertTrue(preview["publishable"])
        approved = ("--approved", preview["approval"])
        self.assertNotEqual(self.run_plan(batch, *approved).returncode, 0)
        self.assertFalse((self.feature / "issues").exists())
        result = self.run_plan(batch, *approved, "--authorized")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(json.loads(result.stdout)["written"])
        for name, body in preview["files"].items():
            self.assertEqual((self.feature / "issues" / name).read_text(), body)
        self.assertFalse((self.feature / ".publish-pending.json").exists())
        path = self.feature / "1-switch.md"
        text = preview["files"][path.name]
        self.assertEqual(text.count("订单号必填"), 1)
        path.write_bytes(text.replace("\n", "\r\n").encode())
        self.assertEqual(parse_ticket(path).snapshot, batch["tickets"][0]["snapshot"])
        for damaged in (text.replace("订单号必填", "选填"), text.replace("v2 ", "v8 "),
                        text.replace("SDD 设计快照 v2", "SDD 设计快照说明"),
                        text.replace("SDD 设计快照 v2", "SDD 设计快照 view"),
                        re.sub(r"(?m)^SDD-Snapshot-v2 .*", "", text),
                        text.replace("SDD-Snapshot-v2", "SDD-Snapshot-v1"),
                        text.replace("SDD-Snapshot-v2", "SDD-Snapshot-v3")):
            path.write_text(damaged)
            with self.assertRaises(ValueError):
                parse_ticket(path)

    def test_business_independent_scope(self):
        for change, error in [
            (lambda b: b["tickets"].pop(), "审核"),
            (lambda b: b["tickets"][0]["snapshot"]["behaviors"]["申请"].pop(), "幂等"),
            (lambda b: b.update(coverage={}), "字段"),
            (lambda b: b["tickets"][1]["snapshot"]["shared"].clear(), "共享"),
            (lambda b: b["tickets"][1]["snapshot"]["shared"].update(C01="v1"), "共享"),
            (lambda b: b["tickets"][1]["snapshot"]["behaviors"].update(未知=["状态机"]), "未知"),
            (lambda b: b["tickets"].append(dict(b["tickets"][0], id="3")), "重复"),
        ]:
            batch = self.business()
            change(batch)
            result = self.run_plan(batch)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stdout)

    def test_business_existing_joint_and_deferred(self):
        batch = self.business()
        preview = json.loads(self.run_plan(batch).stdout)
        issues = self.feature / "issues"
        issues.mkdir()
        (issues / "1-switch.md").write_text(preview["files"]["1-switch.md"])
        batch["tickets"].pop(0)
        batch["confirmed"].update(joint={"申请": "D12"}, deferred={"通知": "D13"},
                                  delivered={"查询": "release-8"})
        batch["confirmed"]["behaviors"].update(通知=["短信"], 查询=["列表"])
        batch["tickets"][0]["snapshot"]["behaviors"]["申请"] = ["状态机"]
        result = self.run_plan(batch)
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(result.stdout)["coverage"]
        self.assertEqual(report["申请"], {"1": ["状态机", "幂等"], "2": ["状态机"]})
        batch["confirmed"]["deferred"]["通知"] = ""
        self.assertNotEqual(self.run_plan(batch).returncode, 0)

    def test_business_markdown_and_unconfirmed_preview(self):
        batch = self.business()
        batch["confirmed"] = None
        preview = json.loads(self.run_plan(batch).stdout)
        self.assertFalse(preview["publishable"])
        self.assertNotIn("coverage", preview)
        self.assertNotEqual(self.run_plan(batch, "--approved", preview["approval"], "--authorized").returncode, 0)
        self.assertFalse((self.feature / "issues").exists())
        row = batch["tickets"][0]
        original = row["outcome"]
        for before, after in [("### 前置", "### 需求"), ("### 前置", "前置"),
                              ("C01 v2", "C01 v3"), ("### 需求", "SDD-Snapshot-v2 假快照")]:
            row["outcome"] = original.replace(before, after)
            self.assertNotEqual(self.run_plan(batch).returncode, 0, after)
        row.pop("snapshot")
        row["outcome"] = original
        self.assertNotEqual(self.run_plan(batch).returncode, 0)

    def signed_review_revision(self):
        revision = dict(source="退款", versions=["v3", "v4"], shared={"C01": ["v2", "v3"]},
                        before={}, after={}, reviewer="审核人", diff="审核增加签名", authorization="D187",
                        decisions={"1": ["unaffected", "申请不涉及签名",
                                         {"status": "verified", "evidence": "申请回放通过"}]})
        design = self.feature / "design.md"
        design.write_text("SDD-Revision " + json.dumps(revision))
        return design, revision

    def test_business_undeclared_shared_rule(self):
        from scripts.lib.business import trailer
        from scripts.lib.tickets import parse_ticket

        batch = self.business()
        preview = json.loads(self.run_plan(batch).stdout)
        row = batch["tickets"][0]
        body = row["outcome"]
        row["outcome"] = body.replace("### 前置", "C02 v1 待审不可通过\n### 前置")
        result = self.run_plan(batch)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("C02", result.stdout)
        result = self.run_plan(batch, "--approved", preview["approval"], "--authorized")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.feature / "issues").exists())

        def section(text):
            return text + "\n\n" + trailer(row["snapshot"], text)

        issues = self.feature / "issues"
        issues.mkdir()
        path = issues / "1-switch.md"
        path.write_text(preview["files"][path.name].replace(section(body), section(row["outcome"])))
        with self.assertRaisesRegex(ValueError, "C02"):
            parse_ticket(path)
        batch["tickets"].pop(0)
        batch["confirmed"]["behaviors"].pop("申请")
        self.assertNotEqual(self.run_plan(batch).returncode, 0)

    def test_business_shared_lines(self):
        from scripts.lib.business import trailer
        from scripts.lib.tickets import parse_ticket

        batch = self.business()
        preview = json.loads(self.run_plan(batch).stdout)
        row = batch["tickets"][0]
        body = row["outcome"]
        original = body + "\n\n" + trailer(row["snapshot"], body)
        path = self.feature / "1-switch.md"

        def read_lines(shared, lines):
            text = body.replace("C01 v2 仅待审可通过", lines)
            snapshot = dict(row["snapshot"], shared=shared)
            section = text + "\n\n" + trailer(snapshot, text)
            path.write_text(preview["files"][path.name].replace(original, section))
            parse_ticket(path)

        rule = "C01 v2.1 仅待审 可通过"
        read_lines({"C01": "v2.1"}, rule)
        for marker in ("无", "无。", "无.", "无共享约束", "无共享约束。", "无共享约束."):
            with self.subTest(marker=marker):
                read_lines({}, marker)
        for invalid in ("无。C02 unknown 禁止", "无共享约束：C02 v1 禁止", "无，两行为独立", "无。。"):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "共享约束"):
                read_lines({}, invalid)
        for extra in ("C02 unknown 禁止", "退款 v1. 禁止", "C02", "C02 禁止", "- C02 v1 禁止"):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "共享约束"):
                read_lines({"C01": "v2.1"}, rule + "\n" + extra)
        with self.assertRaisesRegex(ValueError, "共享约束"):
            read_lines({}, "C02 unknown 禁止")

    def test_business_single_stale_version(self):
        from scripts.lib.tickets import inspect_feature

        batch = self.business()
        preview = json.loads(self.run_plan(batch).stdout)
        design, revision = self.signed_review_revision()
        for args in [(), ("--approved", preview["approval"], "--authorized")]:
            result = self.run_plan(batch, *args)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("原批准摘要不匹配" if args else "C01", result.stdout)
        self.assertFalse((self.feature / "issues").exists())

        # A verified decision permits retaining ticket 1, never creating it on v2.
        first = self.business()
        first["tickets"].pop()
        first["confirmed"]["behaviors"].pop("审核")
        result = self.run_plan(first)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("新票须使用当前共享约束版本", result.stdout)

        issues = self.feature / "issues"
        issues.mkdir()
        (issues / "1-switch.md").write_text(preview["files"]["1-switch.md"])
        self.assertEqual(inspect_feature(self.feature)["ready"], ["1"])
        batch["tickets"].pop(0)
        batch["confirmed"]["behaviors"].pop("申请")
        self.assertNotEqual(self.run_plan(batch).returncode, 0)
        revision["decisions"]["1"][2]["status"] = "unknown"
        design.write_text("SDD-Revision " + json.dumps(revision))
        self.assertEqual(inspect_feature(self.feature)["ready"], [])

    def test_business_cross_batch_compatibility(self):
        from scripts.lib.tickets import inspect_feature

        batch = self.business()
        files = json.loads(self.run_plan(batch).stdout)["files"]
        batch["tickets"].pop(0)
        batch["confirmed"]["behaviors"].pop("申请")
        row, = batch["tickets"]
        for meta in (batch["confirmed"], row["snapshot"]):
            meta.update(version="v4", shared={"C01": "v3"})
        row["outcome"] = row["outcome"].replace("v2 仅待审可通过", "v3 审核需签名")
        second = json.loads(self.run_plan(batch).stdout)["files"]["2-switch.md"]
        issues = self.feature / "issues"
        issues.mkdir()
        (issues / "1-switch.md").write_text(files["1-switch.md"])
        result = self.run_plan(batch)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("C01", result.stdout)
        design, revision = self.signed_review_revision()
        preview = self.run_plan(batch)
        self.assertEqual(preview.returncode, 0, preview.stdout)
        self.assertEqual(json.loads(preview.stdout)["coverage"], {"审核": {"2": ["状态机"]}})
        batch["confirmed"]["behaviors"]["申请"] = ["状态机", "幂等"]
        full = self.run_plan(batch)
        self.assertEqual(full.returncode, 0, full.stdout)
        self.assertEqual(json.loads(full.stdout)["coverage"]["申请"], {"1": ["状态机", "幂等"]})
        batch["confirmed"]["behaviors"].pop("申请")
        published = self.run_plan(batch, "--approved", json.loads(preview.stdout)["approval"],
                                  "--authorized")
        self.assertEqual(published.returncode, 0, published.stdout)
        self.assertEqual((issues / "2-switch.md").read_text(), second)
        self.assertCountEqual(inspect_feature(self.feature)["ready"], ["1", "2"])
        revision["decisions"]["1"][2]["status"] = "unknown"
        design.write_text("SDD-Revision " + json.dumps(revision))
        self.assertEqual(inspect_feature(self.feature)["ready"], [])

    def test_business_batch_counts_only_applicable_existing_behaviors(self):
        batch = self.business()
        preview = json.loads(self.run_plan(batch).stdout)
        issues = self.feature / "issues"
        issues.mkdir()
        (issues / "1-switch.md").write_text(preview["files"]["1-switch.md"])
        batch["tickets"].pop(0)
        batch["confirmed"]["behaviors"].pop("申请")
        batch["tickets"][0]["blocked_by"] = ["1"]
        result = self.run_plan(batch)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["coverage"], {"审核": {"2": ["状态机"]}})
        row = batch["tickets"][0]
        original = row["outcome"]
        row["outcome"] = original.replace("仅待审可通过", "待审不可通过")
        conflict = self.run_plan(batch)
        self.assertNotEqual(conflict.returncode, 0, conflict.stdout)
        self.assertIn("C01", conflict.stdout)
        row["outcome"] = original
        batch["tickets"][0]["blocked_by"] = ["2"]
        self.assertNotEqual(self.run_plan(batch).returncode, 0)

    def test_business_rejects_unknown_shared_version_even_if_both_claim_it(self):
        batch = self.business()
        batch["confirmed"]["shared"]["C01"] = "unknown"
        for row in batch["tickets"]:
            row["snapshot"]["shared"]["C01"] = "unknown"
            row["outcome"] = row["outcome"].replace("C01 v2", "C01 unknown")
        self.assertNotEqual(self.run_plan(batch).returncode, 0)

    def test_business_duplicate_after_fence(self):
        batch = self.business()
        batch["tickets"][1]["outcome"] += "\nSDD-Snapshot-v2 duplicate"
        self.assertNotEqual(self.run_plan(batch).returncode, 0)

    def test_pending_batch_blocks_dispatch_even_when_unreadable(self):
        from scripts.lib.publish import require_complete

        require_complete(self.feature)
        marker = self.feature / ".publish-pending.json"
        for content in ("{", "null", "{}"):
            marker.write_text(content)
            with self.assertRaisesRegex(ValueError, "未核验"):
                require_complete(self.feature)
            self.assertEqual(marker.read_text(), content)

    def candidate(self, data, approval, stop="", *, token=""):
        # 独立进程注入故障，补发通过正式 CLI 验证。
        script = """
import os, sys, argparse, json
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts.lib.publish import execute
feature = Path(sys.argv[2]).resolve()
stop = sys.argv[4]
sync, unlink = os.fsync, os.unlink
marker = feature / ".publish-pending.json"
def arm_swap():
    from scripts.lib.publish import filesystem
    read = filesystem.read_identity
    def swap_after_check(root, relative):
        result = read(root, relative)
        if relative == marker.name:
            filesystem.read_identity = read
            issues = feature / "issues"
            issues.rename(feature / "original")
            issues.mkdir()
        return result
    filesystem.read_identity = swap_after_check
if stop == "swap-before-clear":
    from scripts.lib import publish
    validate = publish.validate_batch
    def validate_then_arm(view, rows, confirmed):
        result = validate(view, rows, confirmed)
        if view.feature == feature:
            arm_swap()
        return result
    publish.validate_batch = validate_then_arm
def interrupt(fd):
    sync(fd)
    if stop == "swap" and marker.exists() and os.path.samestat(os.fstat(fd), feature.stat()):
        arm_swap()
    if marker.exists() and stop.endswith(".md"):
        names = list(json.loads(marker.read_bytes())["files"])
        written = [name for name in names if (feature / "issues" / name).exists()]
        if names.index(stop) == len(written):
            os._exit(77)
def clear(path, *args, **kwargs):
    if stop == "denied" and Path(path).name == ".publish-pending.json":
        raise PermissionError("clear denied")
    if stop == 'clear' and Path(path).name == '.publish-pending.json':
        os._exit(77)
    unlink(path, *args, **kwargs)
os.fsync, os.unlink = interrupt, clear
args = argparse.Namespace(feature=feature, approved=sys.argv[3], authorized=True)
def authorized(target, digest):
    if stop == "revoked" and (feature / "issues/1-switch.md").exists():
        return False
    return target == feature and digest == args.approved
print(json.dumps(execute(args, authorize=authorized if stop == "revoked" else None)))
"""
        return subprocess.run([sys.executable, "-B", "-c", script, SKILL, self.feature,
                               approval, stop], input=json.dumps(data), env=dict(os.environ, SDD_TOKEN=token),
                              text=True, capture_output=True)

    def test_replaced_issues_after_check_keeps_pending_without_redirect(self):
        batch = self.business()
        result = self.candidate(batch, self.digest(batch), "swap")
        self.assertTrue((self.feature / "original").is_dir(), result.stderr)
        self.assertEqual(list((self.feature / "issues").iterdir()), [])
        self.assertTrue((self.feature / ".publish-pending.json").is_file())
        self.assertIn("发布目录", result.stderr)
        self.assertNotEqual(result.returncode, 0)

    def test_replaced_issues_before_clear_keeps_pending(self):
        batch = self.business()
        result = self.candidate(batch, self.digest(batch), "swap-before-clear")
        original = self.feature / "original"
        self.assertEqual(len(list(original.glob("*.md"))), 2, result.stderr)
        self.assertEqual(list((self.feature / "issues").iterdir()), [])
        self.assertTrue((self.feature / ".publish-pending.json").is_file())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("发布目录", result.stderr)

    def test_business_requires_owner_for_active_claim(self):
        self.assertEqual(self.publish([self.migration()]).returncode, 0)
        first = self.feature / "issues/01-switch.md"
        claim = dict(run="r", worker="worker", base="abc", workspace=str(self.feature),
                     started_at="now", signature="a" * 64, requirements_digest="b" * 64)
        first.write_text(first.read_text().replace(
            "status: pending", "status: claimed\nclaim: " + json.dumps(claim)))
        batch = self.business()
        result = self.run_plan(batch, "--approved", self.digest(batch), "--authorized")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(first.parent.iterdir()), [first])

    def test_business_interrupt_and_replay(self):
        from execution.test_ownership import version
        from scripts.lib.publish import require_complete

        for stop, count in [("02-switch.md", 0), ("03-switch.md", 1), ("clear", 2)]:
            with self.subTest(stop=stop):
                self.feature = self.feature.parent / f"spec-test{count}"
                self.feature.mkdir()
                self.assertEqual(self.publish([self.migration()]).returncode, 0)
                first = self.feature / "issues/01-switch.md"
                cli = [sys.executable, "-B", SKILL / "scripts/sdd.py"]
                token = json.loads(subprocess.check_output(
                    [*cli, "acquire", self.feature, "--workspace", self.feature, "--run", "r"]))["token"]
                subprocess.check_output(
                    [*cli, "claim", self.feature, "01", "--worker", "w", "--base", "abc", *version(first)],
                    env=dict(os.environ, SDD_TOKEN=token))
                batch = self.business()
                for row, key in zip(batch["tickets"], ("02", "03")):
                    row["id"] = key
                batch["tickets"][0]["blocked_by"] = ["03"]
                digest = self.digest(batch)
                interrupted = self.candidate(batch, digest, stop, token=token)
                self.assertEqual(interrupted.returncode, 77, interrupted.stderr)
                marker = self.feature / ".publish-pending.json"
                saved = json.loads(marker.read_bytes())
                self.assertEqual(set(saved["files"]), {"02-switch.md", "03-switch.md"})
                self.assertEqual(saved["approval"], digest)
                with self.assertRaisesRegex(ValueError, "未核验.*02-switch.md.*03-switch.md"):
                    require_complete(self.feature)
                issues = self.feature / "issues"
                existing = {p: p.stat().st_mtime_ns for p in issues.glob("*.md")}
                self.assertEqual(len(existing), count + 1)
                approved = ("--approved", digest, "--authorized")
                self.assertNotEqual(self.run_plan(batch, *approved, token="wrong").returncode, 0)
                self.assertNotEqual(self.run_plan(batch, "--approved", digest, token=token).returncode, 0)
                self.assertTrue(marker.exists())
                self.assertEqual(existing.keys(), set(issues.glob("*.md")))
                for attempt in range(2):
                    result = self.run_plan(saved["input"], *approved, token=token)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["statuses"]["01"], "claimed")
                    self.assertEqual(json.loads(result.stdout)["written"], attempt == 0 and count < 2)
                    require_complete(self.feature)
                    self.assertEqual(len(list(issues.glob("*.md"))), 3)
                    self.assertEqual(existing, {p: p.stat().st_mtime_ns for p in existing})

    def test_recovery_preserves_foreign_changes(self):
        for mode in ("replacement", "ticket", "spec", "collision", "missing-field"):
            with self.subTest(mode=mode):
                self.feature = self.feature.parent / ("spec-" + mode)
                self.feature.mkdir()
                batch = self.business()
                digest = self.digest(batch)
                result = self.candidate(batch, digest, "2-switch.md")
                self.assertEqual(result.returncode, 77, result.stderr)
                marker = self.feature / ".publish-pending.json"
                issues = self.feature / "issues"
                if mode == "replacement":
                    other = self.feature / "copy"
                    other.write_bytes(marker.read_bytes())
                    other.replace(marker)
                elif mode == "missing-field":
                    saved = json.loads(marker.read_bytes())
                    del saved["files"]
                    marker.write_text(json.dumps(saved, sort_keys=True))
                elif mode == "spec":
                    (self.feature / "spec.md").write_text("changed")
                else:
                    name = "1-switch.md" if mode == "ticket" else "2-switch.md"
                    (issues / name).write_text("foreign")
                def contents():
                    return {p: p.read_bytes() for p in self.feature.rglob("*") if p.is_file()}
                before = contents()
                self.assertNotEqual(self.candidate(batch, digest).returncode, 0)
                self.assertEqual(contents(), before)

    def test_readiness_during_publication(self):
        from scripts.lib.ownership import locked
        from scripts.lib.publish import require_complete

        with locked(self.feature):
            with self.assertRaisesRegex(ValueError, "正在写入"):
                require_complete(self.feature)
            require_complete(self.feature, locked=True)

    def test_revoked_after_first_write_and_failed_clear(self):
        batch = self.business()
        digest = self.digest(batch)
        marker = self.feature / ".publish-pending.json"
        issues = self.feature / "issues"
        revoked = self.candidate(batch, digest, "revoked")
        self.assertIn("未获发布写权", revoked.stderr)
        self.assertEqual([p.name for p in issues.glob("*.md")], ["1-switch.md"])
        original = marker.read_bytes()
        denied = self.candidate(batch, digest, "denied")
        self.assertIn("clear denied", denied.stderr)
        self.assertEqual(marker.read_bytes(), original)
        self.assertEqual(len(list(issues.glob("*.md"))), 2)
        result = self.candidate(batch, digest)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["written"])
        self.assertFalse(marker.exists())

    def test_invalid_execution_prevents_business_registration(self):
        batch = self.business()
        digest = self.digest(batch)
        (self.feature / "execution.yaml").write_text("other: {format_version: 999}")
        self.assertNotEqual(self.candidate(batch, digest).returncode, 0)
        self.assertFalse((self.feature / ".publish-pending.json").exists())
        self.assertFalse((self.feature / "issues").exists())
