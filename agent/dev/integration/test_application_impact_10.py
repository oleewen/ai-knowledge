"""应用票 10，共用四层联邦公开查询样例。"""
import json
import subprocess
import unittest

import test_data_ownership_15 as data
from test_four_layer_federation import SAMPLES

MS = "APP-FF/MS-PARCEL"
AS = MS + "/AS-ETA"
API = MS + "/API-ETA"


class ImpactTests(unittest.TestCase):
    entity = data.DataOwnershipTests.entity

    def setUp(self):
        data.DataOwnershipTests.setUp(self)
        self.fx.place([r for r in SAMPLES if r[0] in ("AC", "AS", "API", "FT", "UC")] + [
            ("TBL", "TBL-REFUND", "data", "application", "ENT-ORDER")],
            rels={"AC-ETA": f"- implements_to: {MS}\n",
                  AS: f"- implements_to: {MS}\n- implements_to: AC-ETA\n",
                  API: f"- implements_to: {MS}\n- implements_to: {AS}\n- maps_to: UC-ETA\n",
                  "UC-ETA": "- parent: FT-ETA\n",
                  "TBL-REFUND": "- implements_to: ENT-ORDER\n"},
            extras={"AC-ETA": dict(data_evidence=["read:ENT-ORDER"]),
                    AS: dict(data_evidence=["write:TBL-REFUND"]),
                    "TBL-REFUND": dict(field_evidence=json.dumps({"reason": "ENT-ORDER.refund"}))})
        self.entity("ENT-ORDER", "DD-ORDER", {"refund": dict(
            authoritative_source="退款", writers=["售后"], consumers=[API, "消息订阅-v1"])})
        self.roots = [root / "docs" for root in self.fx.roots.values()]

    def freeze(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.fx.base)
        git("init", "-q")
        git("add", ".")
        self.addCleanup(lambda: self.assertEqual(b"", git("diff", "--name-only")))
        self.addCleanup(lambda: self.assertEqual(b"", git("ls-files", "--others")))

    def test_refund_access(self):
        self.freeze()
        from modules.knowledge.federation.application_impact import query_field_impact
        report = query_field_impact(data.DataOwnershipTests.query(self, self.docs, self.roots[-1]),
                                    "ENT-ORDER.refund")
        self.assertEqual({"TBL-REFUND.reason": {"read": [], "write": [AS]}}, report["structures"])
        self.assertEqual(["write:ENT-ORDER"], report["access"][AS]["AC-ETA"]["unexpected"])
        self.assertEqual(["read:ENT-ORDER"], report["access"][AS]["AC-ETA"]["missing"])

    def test_old_rows_and_consumers(self):
        self.freeze()
        from modules.knowledge.federation.application_impact import query_field_impact
        lineage = data.DataOwnershipTests.query(self, self.docs, self.roots[-1])
        report = query_field_impact(lineage, "ENT-ORDER.refund",
                                    history={"missing": True}, unknown_value={API: True, "消息订阅-v1": False})
        self.assertEqual({"missing": True, "null": None}, report["history"])
        self.assertEqual({API: True, "消息订阅-v1": False}, report["consumers"])
        self.assertIn("历史数据 null 待核实", report["gaps"])
        self.assertIn("消息订阅-v1 不兼容未知值", report["gaps"])
        self.assertIsNone(query_field_impact(lineage, "ENT-ORDER.refund")["consumers"][API])

    def middleware(self):
        self.fx.place([r for r in SAMPLES if r[0] in ("MW", "CMP")] + [
            ("MW", "MW-CACHE", "technical", "application", None)],
            rels={"MW-KAFKA": "- implements_to: APP-FF\n- implemented_by: CMP-CONSUMER\n",
                  "MW-CACHE": "- implements_to: APP-FF\n- implemented_by: CMP-CONSUMER\n",
                  "CMP-CONSUMER": "- implements_to: APP-FF\n- implements_to: MW-KAFKA\n- implements_to: MW-CACHE\n"})
        self.freeze()

    def test_failure_by_binding(self):
        self.middleware()
        from modules.knowledge.federation.application_impact import query_middleware_impact
        calls = [("MW-KAFKA", "CMP-CONSUMER", AS), ("MW-KAFKA", None, API)]
        result = query_middleware_impact(self.roots, "MW-KAFKA", calls=calls)
        self.assertEqual(["CMP-CONSUMER"], result["components"])
        self.assertEqual([AS], result["operations"])
        self.assertEqual([API], result["entries"])
        self.assertEqual(["AC-ETA"], result["capabilities"])
        self.assertEqual(["FT-ETA"], result["features"])
        cache = query_middleware_impact(self.roots, "MW-CACHE", calls=calls)
        self.assertEqual([], cache["operations"])
        self.assertTrue(cache["gaps"])

    def test_static_limits_do_not_prove_runtime(self):
        self.middleware()
        from modules.knowledge.federation.application_impact import query_middleware_impact
        result = query_middleware_impact(self.roots, "MW-CACHE", limits={"ttl_s": 300, "timeout_ms": 1000},
                                         configured={"ttl_s": 600})
        self.assertEqual({"limit": 300, "configured": 600, "excess": 300}, result["config"]["ttl_s"])
        self.assertIsNone(result["config"]["timeout_ms"]["excess"])
        self.assertEqual("UNVERIFIED", result["runtime"])

    def test_declared_dependencies_without_call_evidence(self):
        self.fx.place([r for r in SAMPLES if r[0] in ("AS", "API")],
                      rels={AS: f"- implements_to: {MS}\n- implements_to: AC-ETA\n- uses_to: CMP-CONSUMER\n",
                            API: f"- implements_to: {MS}\n- implements_to: {AS}\n- uses_to: MW-CACHE\n"})
        self.middleware()
        from modules.knowledge.federation.application_impact import query_middleware_impact
        result = query_middleware_impact(self.roots, "MW-KAFKA")
        self.assertEqual([AS], result["operations"])
        self.assertEqual([API], result["entries"])
        self.assertIn("CMP-CONSUMER 多绑定调用待核实", result["gaps"])
        cache = query_middleware_impact(self.roots, "MW-CACHE")
        self.assertEqual([API], cache["direct"])
