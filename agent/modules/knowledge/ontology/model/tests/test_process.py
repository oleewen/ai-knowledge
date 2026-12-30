"""06 通过 I01 验证场景、流程位置和角色声明，不推断实际执行。"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_domains import check


class Process(unittest.TestCase):
    def test_role_belongs_to_an_arrangement_not_the_activity(self):
        cli = Path(__file__).resolve().parents[3] / "instance/cli/scripts/validate_knowledge.py"
        rows = [solution(), row("RR-BUYER", "BS-A"),
                row("ACT-REGISTER", "BS-A", roles=["RR-BUYER"])]
        for model, code in (("definitions-1", 0), ("definitions-2", 1)):
            snapshot = dict(model=model, validation="full", definitions=rows)
            result = subprocess.run([sys.executable, "-B", str(cli), "--definitions", "--json"],
                                    input=json.dumps(snapshot), text=True, capture_output=True)
            self.assertEqual(code, result.returncode, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual("FAIL" if code else "PASS", report["status"])
            if code:
                self.assertRegex(report["checks"][0]["evidence"], "ACT-REGISTER.*roles")

    def test_b07_repeated_activity_keeps_each_roles_by_position_after_reordering(self):
        register = row("ACT-REGISTER", "BS-A", dict(result="取消申请已登记"))
        original = deepcopy(register)
        positions = [
            dict(local_id="POS-SELF", activity="ACT-REGISTER", service_mode="self_service",
                 primary_role="RR-BUYER", executing_role="RR-BUYER"),
            dict(local_id="POS-PROXY", activity="ACT-REGISTER", service_mode="proxy",
                 primary_role="RR-OWNER", executing_role="RR-AGENT"),
        ]
        rows = [solution(), register, row("RR-BUYER", "BS-A"), row("RR-OWNER", "BS-A"),
                row("RR-AGENT", "BS-A"), row("BP-CANCEL", "BS-A", dict(activities=positions))]
        graph = check(*rows)
        bindings = graph["BP-CANCEL"]["positions"]
        self.assertEqual("RR-BUYER", bindings["POS-SELF"]["executing_role"])
        self.assertEqual("RR-AGENT", bindings["POS-PROXY"]["executing_role"])
        self.assertEqual("RR-OWNER", bindings["POS-PROXY"]["primary_role"])
        self.assertEqual("proxy", bindings["POS-PROXY"]["service_mode"])
        self.assertEqual([("executing_role", "BP-CANCEL")], graph["RR-AGENT"]["incoming"])
        self.assertEqual([("belongs_to", "BS-A")], graph["ACT-REGISTER"]["edges"])
        positions.reverse()
        self.assertEqual(bindings, check(*rows)["BP-CANCEL"]["positions"])
        self.assertEqual(original, register)
        partial = check(*rows, visible=["BP-CANCEL", "ACT-REGISTER", "RR-BUYER"])
        self.assertNotIn("RR-AGENT", str(partial))
        self.assertNotIn("RR-OWNER", str(partial))
        self.assertNotIn("POS-SELF", str(check(*rows, visible=["BP-CANCEL"])))

    def test_s08_entrances_share_one_goal_and_result_within_a_solution(self):
        cancel = dict(goal="买家取消订单", trigger="提交取消申请", scope="发货前",
                      result="订单已取消且申请已结清")
        refund = dict(cancel, result="退款异常已追回", trigger="退款失败")
        rows = [solution(), row("SCN-CANCEL", "BS-A", cancel), row("SCN-RECOVER", "BS-A", refund),
                row("BP-SELF", "BS-A", scenario=["SCN-CANCEL"]),
                row("BP-PROXY", "BS-A", scenario=["SCN-CANCEL", "SCN-RECOVER"])]
        graph = check(*rows)
        self.assertEqual("订单已取消且申请已结清", graph["SCN-CANCEL"]["result"])
        self.assertCountEqual([("scenario", "BP-SELF"), ("scenario", "BP-PROXY")],
                              graph["SCN-CANCEL"]["incoming"])
        self.assertEqual([("scenario", "BP-PROXY")], graph["SCN-RECOVER"]["incoming"])
        check(*rows, solution("BS-B"), row("SCN-OTHER", "BS-B", cancel))
        with self.assertRaisesRegex(ValueError, "SCN-SECOND.*复用"):
            check(*rows, row("SCN-SECOND", "BS-A", dict(cancel, trigger="客服代录申请")))
        for field in cancel:
            incomplete = cancel.copy()
            del incomplete[field]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "SCN-BAD.*" + field):
                check(solution(), row("SCN-BAD", "BS-A", incomplete))

    def test_bp_orchestrates_typed_positions_and_an_internal_refund_flow(self):
        positions = [
            dict(local_id="POS-DECIDE", control="branch"),
            dict(local_id="POS-CANCEL", activity="ACT-CANCEL"),
            dict(local_id="POS-REFUND", subprocess="BP-REFUND"),
            dict(local_id="POS-LIMIT", extension_point="EP-LIMIT"),
        ]
        rows = [solution(), row("DC-REFUND", "BS-A"), row("EP-LIMIT", "DC-REFUND"),
                row("BP-REFUND", "BS-A"), row("ACT-CANCEL", "BS-A", dict(result="订单已取消")),
                row("BP-TIMEOUT", "BS-A", dict(activities=positions))]
        graph = check(*rows)
        self.assertEqual([("belongs_to", "BS-A")], graph["BP-REFUND"]["edges"])
        self.assertEqual([("subprocess", "BP-TIMEOUT")], graph["BP-REFUND"]["incoming"])
        self.assertEqual([("extension_point", "BP-TIMEOUT")], graph["EP-LIMIT"]["incoming"])
        by_id = graph["BP-TIMEOUT"]["positions"]
        self.assertEqual(dict(control="branch"), by_id["POS-DECIDE"])
        self.assertEqual(dict(activity="ACT-CANCEL"), by_id["POS-CANCEL"])
        self.assertEqual(dict(subprocess="BP-REFUND"), by_id["POS-REFUND"])
        self.assertEqual(dict(extension_point="EP-LIMIT"), by_id["POS-LIMIT"])
        partial = check(*rows, visible=["BP-TIMEOUT", "ACT-CANCEL"])
        self.assertEqual({"POS-DECIDE", "POS-CANCEL"}, set(partial["BP-TIMEOUT"]["positions"]))
        for invalid in (dict(local_id="POS-EMPTY"), dict(subprocess="BP-REFUND"),
                        dict(local_id="POS-DECIDE", subprocess="BP-REFUND"),
                        dict(local_id="POS-BAD", activity="ACT-CANCEL", control="wait"),
                        dict(local_id="POS-BAD", subprocess="BP-REFUND", extension_point="EP-LIMIT"),
                        dict(local_id="POS-BAD", extension_point="ACT-CANCEL"),
                        dict(local_id="POS-BAD", control="technical")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "BP-TIMEOUT"):
                check(*rows[:-1], row("BP-TIMEOUT", "BS-A", dict(activities=positions + [invalid])))

    def test_only_activity_positions_and_operating_mode_ei_bind_roles(self):
        rows = [solution(), row("RR-BUYER", "BS-A"), row("DC-A", "BS-A"),
                row("EP-A", "DC-A"), row("BP-SUB", "BS-A")]
        for target in (dict(control="branch"), dict(subprocess="BP-SUB"), dict(extension_point="EP-A")):
            for role in ("primary_role", "executing_role"):
                pos = dict(local_id="POS-A", **target, **{role: "RR-BUYER"})
                with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, "BP-A.*POS-A"):
                    check(*rows, row("BP-A", "BS-A", dict(activities=[pos])))

        def implementation(**attrs):
            return row("EI-A", "BS-A", attrs, implements=["EP-A"])

        mode = dict(kind="operating_mode", service_mode="self_service")
        graph = check(*rows, implementation(**mode, executing_role="RR-BUYER"))
        self.assertEqual([("executing_role", "EI-A")], graph["RR-BUYER"]["incoming"])
        with self.assertRaises(ValueError):
            check(*rows, implementation(executing_role="RR-BUYER"))
        for role in ("primary_role", "executing_role"):
            with self.subTest(role=role), self.assertRaises(ValueError):
                check(*rows, implementation(**mode, **{role: ["RR-BUYER", "RR-BUYER"]}))

    def test_automatic_check_can_declare_business_meaning_without_a_role(self):
        pos = dict(local_id="POS-CHECK", activity="ACT-CHECK")
        rows = [solution(), row("BP-A", "BS-A", dict(activities=[pos]))]
        graph = check(*rows, row("ACT-CHECK", "BS-A", dict(meaning="核实取消资格")))
        self.assertEqual(dict(activity="ACT-CHECK"), graph["BP-A"]["positions"]["POS-CHECK"])
        with self.assertRaisesRegex(ValueError, "ACT-CHECK.*属性"):
            check(*rows, row("ACT-CHECK", "BS-A", dict(control="branch")))
