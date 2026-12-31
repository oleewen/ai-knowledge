"""05 通过只读预览和统一校验检查对象身份与单实例写入。"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_domains import check


def lifecycle(initial, terminal):
    return dict(local_id="DIM-LIFE", states=[initial, terminal], initial=initial, terminal=[terminal])


def order_with_payment():
    life = lifecycle("待确认", "已取消")
    payment = lifecycle("待支付", "已支付") | dict(local_id="DIM-PAY")
    cancel = {"local_id": "TR-CANCEL", "dimension": "DIM-LIFE", "from": "待确认", "to": "已取消"}
    return row("BO-ORDER", "BS-A", dict(state_dimensions=[life, payment], transitions=[cancel]))


class Objects(unittest.TestCase):
    def test_b08_unified_validation_counts_instances_before_graph_deduplication(self):
        cli = Path(__file__).resolve().parents[3] / "instance/cli/scripts/validate_knowledge.py"
        order = dict(bo="BO-ORDER", instance="当前订单")
        for other in (None, dict(bo="BO-CANCELLATION", instance="取消申请"),
                      dict(bo="BO-ORDER", instance="另一笔订单")):
            with self.subTest(other=other):
                writes = [order, other] if other else [order]
                rows = [solution(), row("BO-ORDER", "BS-A"), row("BO-CANCELLATION", "BS-A"),
                        row("ACT-CANCEL", "BS-A", dict(writes=writes))]
                snapshot = dict(model="definitions-2", validation="full", definitions=rows)
                result = subprocess.run([sys.executable, "-B", str(cli), "--definitions", "--json"],
                                        input=json.dumps(snapshot), capture_output=True, text=True)
                self.assertEqual(1 if other else 0, result.returncode, result.stdout + result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual("FAIL" if other else "PASS", report["status"])
                if other:
                    self.assertRegex(report["checks"][0]["evidence"], "ACT-CANCEL.*一个 BO 实例")

    def test_receiver_reads_multiple_objects_and_writes_only_its_local_order(self):
        rows = [solution("BS-TRADE"), solution("BS-FULFILL"),
                row("BO-TRADE", "BS-TRADE"), row("BO-FULFILL", "BS-FULFILL")]
        reads = ["BO-TRADE", "BO-FULFILL"]
        check(*rows, row("ACT-CHECK", "BS-FULFILL", reads=reads))
        write = dict(bo="BO-FULFILL", instance="待交接订单")
        adapt = row("ACT-ADAPT", "BS-FULFILL", dict(writes=[write]), reads=reads)
        graph = check(*rows, adapt)
        self.assertCountEqual([("belongs_to", "BS-FULFILL"), ("reads", "BO-TRADE"),
                               ("reads", "BO-FULFILL"), ("writes", "BO-FULFILL")],
                              graph["ACT-ADAPT"]["edges"])
        self.assertEqual([("reads", "ACT-ADAPT")], graph["BO-TRADE"]["incoming"])
        with self.assertRaisesRegex(ValueError, "ACT-ADAPT.*跨宿主"):
            write["bo"] = "BO-TRADE"
            check(*rows, adapt)

    def test_same_named_orders_have_independent_state_dimensions(self):
        trade = row("BO-TRADE", "BS-TRADE", dict(name="订单", state_dimensions=[
            lifecycle("待确认", "已取消")]))
        source = deepcopy(trade)
        local = lifecycle("待交接", "已签收")
        fulfill = row("BO-FULFILL", "BS-FULFILL", dict(name="订单", state_dimensions=[local]),
                      related=["BO-TRADE"])
        rows = [solution("BS-TRADE"), solution("BS-FULFILL"), fulfill, trade]
        graph = check(*rows)
        self.assertIn(("belongs_to", "BS-TRADE"), graph["BO-TRADE"]["edges"])
        self.assertIn(("belongs_to", "BS-FULFILL"), graph["BO-FULFILL"]["edges"])
        local["states"].append("在途")
        check(*rows)
        self.assertEqual(source, trade)
        for patch in (dict(initial="待确认"), dict(terminal=["已取消"])):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "BO-FULFILL.*DIM-LIFE"):
                check(*rows[:2], trade, row("BO-FULFILL", "BS-FULFILL",
                                           dict(state_dimensions=[local | patch])))
        with self.assertRaisesRegex(ValueError, "属性"):
            check(*rows, row("BO-OTHER", "BS-FULFILL", dict(local_extensions=[])))

    def test_order_items_are_local_but_independent_applications_are_objects(self):
        item = dict(local_id="PART-ITEM", name="订单项", local_identity="订单内行号")
        order = row("BO-ORDER", "BS-A", dict(components=[item]), related=["BO-CANCELLATION"])
        application = row("BO-CANCELLATION", "BS-A", dict(name="取消申请", state_dimensions=[
            lifecycle("处理中", "已批准")]))
        graph = check(solution(), order, application)
        self.assertNotIn("PART-ITEM", graph)
        self.assertIn(("related", "BO-ORDER"), graph["BO-CANCELLATION"]["incoming"])
        independent = dict(local_id="PART-REQUEST", name="取消申请",
                           independent_identity=True, independent_lifecycle=True)
        order["attributes"]["components"].append(independent)
        with self.assertRaisesRegex(ValueError, "BO-ORDER.*PART-REQUEST.*另建 BO"):
            check(solution(), order, application)
        order["attributes"]["components"] = [item, item]
        with self.assertRaisesRegex(ValueError, "局部标识"):
            check(solution(), order, application)

    def test_create_writes_order_with_its_own_items_only(self):
        order = row("BO-ORDER", "BS-A", dict(components=[dict(local_id="PART-ITEM", name="订单项")]))
        other = row("BO-OTHER", "BS-A", dict(components=[dict(local_id="PART-OTHER", name="附件")]))
        write = dict(bo="BO-ORDER", instance="新订单", components=["PART-ITEM"])
        create = row("ACT-CREATE", "BS-A", dict(writes=[write]))
        rows = [solution(), create, order, other]
        self.assertEqual([("writes", "ACT-CREATE")], check(*rows)["BO-ORDER"]["incoming"])
        for component in ("PART-OTHER", "BO-OTHER", "BO-ORDER/PART-ITEM"):
            write["components"] = [component]
            with self.subTest(component=component), self.assertRaisesRegex(ValueError, "ACT-CREATE.*组成部分"):
                check(*rows)

    def test_transition_requires_a_stable_id_and_both_states_in_its_dimension(self):
        order = order_with_payment()
        check(solution(), order)
        transitions = order["attributes"]["transitions"]
        cancel = transitions[0]
        for patch in ({"from": "待支付"}, {"to": "已支付"}, {"to": "不存在"},
                      {"dimension": "DIM-UNKNOWN"}):
            transitions[0] = cancel | patch
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "BO-ORDER.*TR-CANCEL.*维度"):
                check(solution(), order)
        for records in ([cancel, cancel], [cancel | dict(local_id="")],
                        [{"dimension": "DIM-LIFE", "from": "待确认", "to": "已取消"}]):
            order["attributes"]["transitions"] = records
            with self.subTest(records=records), self.assertRaises(ValueError):
                check(solution(), order)

    def test_multiple_causes_trace_to_the_written_objects_local_transition(self):
        write = dict(bo="BO-ORDER", instance="当前订单", transitions=["TR-CANCEL"])
        buyer = row("ACT-CANCEL", "BS-A", dict(writes=[write]))
        timeout = row("ACT-TIMEOUT", "BS-A", dict(writes=[write]))
        rows = [solution(), buyer, timeout, order_with_payment(), row("BO-OTHER", "BS-A")]
        graph = check(*rows)
        for act in ("ACT-CANCEL", "ACT-TIMEOUT"):
            self.assertIn(("writes", act), graph["BO-ORDER"]["incoming"])
            self.assertEqual(["BO-ORDER/TR-CANCEL"], graph[act]["triggers"])
        partial = check(*rows, visible=["ACT-CANCEL", "BS-A"])
        self.assertNotIn("BO-ORDER", str(partial))
        self.assertNotIn("TR-CANCEL", str(partial))
        for patch in (dict(bo="BO-OTHER"), dict(transitions=["TR-OTHER"])):
            bad = row("ACT-OTHER", "BS-A", dict(writes=[write | patch]), reads=["BO-ORDER"])
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "ACT-OTHER.*转换"):
                check(*rows, bad)

    def test_bp_describes_intermediate_state_and_recovery_between_separate_writes(self):
        cancel = row("ACT-CANCEL", "BS-A", dict(writes=[dict(bo="BO-ORDER", instance="订单")]))
        settle = row("ACT-SETTLE", "BS-A", dict(writes=[dict(bo="BO-CANCELLATION", instance="申请")]))
        rows = [solution(), row("BO-ORDER", "BS-A"), row("BO-CANCELLATION", "BS-A"), cancel, settle]
        positions = [dict(local_id="POS-CANCEL", activity="ACT-CANCEL"),
                     dict(local_id="POS-SETTLE", activity="ACT-SETTLE")]
        states = dict(intermediate_states=["订单已取消，申请仍在处理中"])
        recovery = dict(recovery="凭取消记录幂等重试结清，失败转人工，不重复取消")
        bp = row("BP-CANCEL", "BS-A", dict(activities=positions, **states, **recovery))
        graph = check(*rows, bp)
        for act in ("ACT-CANCEL", "ACT-SETTLE"):
            self.assertIn(("activity", "BP-CANCEL"), graph[act]["incoming"])
        for partial in (states, recovery):
            with self.subTest(partial=partial), self.assertRaisesRegex(ValueError, "BP-CANCEL.*恢复"):
                check(*rows, row("BP-CANCEL", "BS-A", dict(activities=positions, **partial)))
            with self.assertRaisesRegex(ValueError, "ACT-OTHER.*属性"):
                check(*rows, row("ACT-OTHER", "BS-A", partial))
