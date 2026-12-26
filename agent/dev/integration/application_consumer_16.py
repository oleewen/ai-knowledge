"""只从隔离安装的公开查询读取取消、退款示例。"""
import unittest

from modules.knowledge.federation.application_impact import query_field_impact
from modules.knowledge.ontology.query.business_solution import assess_scope, system_traceability_view


class Orders(unittest.TestCase):
    def test_refund_exemption_does_not_exempt_stock(self):
        stock = dict(id="C02", linked=True, evidence="stock:O1")
        refund = dict(id="C03", required=False, evidence="SR-CANCEL#unpaid")
        unpaid = assess_scope([stock, refund])
        self.assertEqual(["已承接", "无需承接"], [r["status"] for r in unpaid["targets"]])
        self.assertEqual(["C02"], assess_scope([dict(id="C02"), refund])["summary"]["unknown"])
        paid = assess_scope([stock, dict(id="C03")])
        self.assertEqual(["C03"], paid["summary"]["unknown"])

    def test_support_reuses_cancel_without_inheriting_buyer_permission(self):
        host = "APP-ORDER/MS-ORDER/"
        shared = dict(use_case="UC-CANCEL", operation=host + "AS-CANCEL")
        buyer = dict(shared, role="RR-BUYER", entry=host + "API-CANCEL", channel="web",
                     permission="own", check_location="Buyer.verifyOwner")
        force = dict(shared, role="RR-SUPPORT", entry=host + "API-FORCE", channel="console",
                     permission="force", check_location="Support.verifyAgent")

        def trace(path):
            scope = dict(role="RR-SUPPORT", step="S1", identity={"region": "cn"})
            return system_traceability_view(
                product={"id": "PD-ORDER"}, systems=[{"product": "PD-ORDER"}],
                use_cases=[dict(id="UC-CANCEL", **scope)], entry_paths=[buyer, path],
                channel="console", **scope)

        self.assertEqual([], trace(dict(force, candidate=True))["checked_paths"])
        missing = dict(force, check_location="")
        self.assertEqual([missing], trace(missing)["possible_bypasses"])
        self.assertEqual([force], trace(force)["checked_paths"])

    def test_refund_reason_exposes_history_and_subscriber_gaps(self):
        lineage = dict(entities={"ENT-ORDER": dict(
            physical={"TBL-R": {"write": ["APP-ORDER/MS-ORDER/AS-REFUND"]}},
            groups={"refund": {"consumers": ["API", "消息"]}})},
            fields={"TBL-R": {"reason": "ENT-ORDER.refund"}}, access={}, gaps=[])
        result = query_field_impact(lineage, "ENT-ORDER.refund", history={"missing": True},
                                    unknown_value={"API": True, "消息": False})
        self.assertIn("TBL-R.reason", result["structures"])
        self.assertIn("历史数据 null 待核实", result["gaps"])
        self.assertIn("消息 不兼容未知值", result["gaps"])
