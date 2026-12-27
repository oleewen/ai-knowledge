"""B14 交易与履约沿不同业务库继承同一企业契约。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance
from modules.knowledge.federation.identity_contract import query_identity
from modules.knowledge.federation.identity_handoff import query_handoff


class OrderIdentityTests(unittest.TestCase):
    reports = inheritance.IdentityTests.reports
    declare = inheritance.IdentityTests.declare

    def setUp(self):
        inheritance.IdentityTests.setUp(self)
        self.target = self.fx.roots["application"] / "docs"
        self.fx.place([("VO", "VO-ORDER-IDENTITY", "business", "application", None)],
                      extras={"VO-ORDER-IDENTITY": {"identity_contract": "BI-ORDER"}})
        business = self.fx.roots["business"]
        self.trade = self.fx.base / "trade" / "docs"
        (self.trade / "knowledge").mkdir(parents=True)
        (self.trade.parent / ".docsconfig").write_text(
            (business / ".docsconfig").read_text().replace("REPO_DIR=business", "REPO_DIR=trade"))
        (self.trade / "knowledge-links.yaml").write_bytes(
            (business / "docs/knowledge-links.yaml").read_bytes())
        sample = Path(__file__).resolve().parents[3] / "enterprise/knowledge/business/BI/BI-ORDER.md"
        self.fx.paths["BI-ORDER"].write_bytes(sample.read_bytes())

    def transfer(self, order, **kwargs):
        return query_handoff(self.trade, "BI-ORDER", self.target, "BI-ORDER",
                             values={"region": "跨境"}, sources={"region": "explicit"},
                             objects={"BO-ORDER": order}, **kwargs)

    def test_shared_contract(self):
        self.assertFalse(query_identity(self.trade, "BI-ORDER")["dimensions"]["customer"]["required"])
        result = self.transfer({})
        self.assertEqual("PASS", result["status"])
        self.assertEqual({"region": "region"}, result["mapped_from"])

    def fulfilment(self):
        self.declare("BO-ORDER", [dict(
            id="customer", required=True, lookup=["BO-ORDER", "customer_type"],
            value_sources=["explicit", "handoff_context", "business_object_lookup"])])
        self.declare("SYS-FF", [dict(
            id="warehouse", semantics="仓库类型", required=True,
            lookup=["BO-ORDER", "storage"], value_sources=["business_object_lookup"])],
            [{"when_values": {"region": "跨境"}, "requires_values": {"warehouse": "保税仓"}}])

    def test_cross_border_order(self):
        self.fulfilment()
        order = {"customer_type": "零售", "storage": "保税仓"}
        result = self.transfer(order)
        self.assertEqual("PASS", result["status"])
        self.assertEqual({"region": "跨境", "customer": "零售", "warehouse": "保税仓"}, result["values"])
        self.assertEqual("business_object_lookup", result["value_sources"]["customer"])
        explicit = self.transfer({"storage": "保税仓"}, explicit={"customer": "零售"})
        self.assertEqual("PASS", explicit["status"])
        self.assertEqual(result["value_key"], explicit["value_key"])
        invalid = self.transfer(dict(order, storage="普通仓"))
        self.assertEqual("FAIL", invalid["status"])
        self.assertIn("warehouse", str(invalid["errors"]))
        self.assertIsNone(invalid["value_key"])

    def test_missing_evidence(self):
        self.fulfilment()
        for order, gap in [({"customer": "零售", "storage": "保税仓"}, "customer"),
                           ({"customer_type": "零售", "warehouse": "保税仓"}, "warehouse")]:
            with self.subTest(gap=gap):
                result = self.transfer(order)
                self.assertEqual("UNVERIFIED", result["status"])
                self.assertEqual([gap], result["missing"])
                self.assertIsNone(result["value_key"])
                self.assertFalse(result["default_policy_used"])
                self.assertFalse(result["input_obligation_changed"])

    def test_layer_validation(self):
        self.fulfilment()
        for layer in inheritance.federation.LAYERS:
            dims = query_identity(self.fx.roots[layer] / "docs", "BI-ORDER")["dimensions"]
            self.assertEqual(layer != "enterprise", dims["customer"]["required"])
            self.assertEqual(layer in ("system", "application"), "warehouse" in dims)
            for cli, code, report in self.reports(layer):
                with self.subTest(layer=layer, cli=cli):
                    self.assertIn(code, (0, 2), str(report)[:1200])
                    if cli == "unified":
                        self.assertNotIn("coverage.empty", [c["rule"] for c in report["checks"]])
                    else:
                        self.assertIn("SHACL 通过", report["messages"])

    def test_same_name_without_mapping(self):
        self.fulfilment()
        dims = query_identity(self.trade, "BI-ORDER")["dimensions"]
        self.fx.place([row for row in inheritance.federation.SAMPLES if row[1] == "BI-ORDER"],
                      extras={"BI-ORDER": {"dimensions": json.dumps(list(dims.values())),
                                           "dimension_mapping": '{"BI-ORDER":{"region":"region"}}'}})
        result = query_handoff(self.trade, "BI-ORDER", self.target, "BI-ORDER",
                               values={"region": "跨境", "customer": "零售"},
                               sources={"region": "explicit", "customer": "explicit"},
                               objects={"BO-ORDER": {"storage": "保税仓"}})
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertEqual(["customer"], result["missing"])
        self.assertEqual({"customer": "零售"}, result["retained_context"])

    def test_unknown_rule_dimension(self):
        self.fulfilment()
        self.declare("SYS-FF", [], [{"when_values": {"region": "跨境"},
                                     "requires_values": {"unknown": "保税仓"}}])
        with self.assertRaisesRegex(ValueError, "组合约束无效.*unknown"):
            self.transfer({})

    def test_migration(self):
        self.fulfilment()
        result = self.fx.run([sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                              *map(str, self.fx.roots.values()), str(self.trade.parent)])
        report = json.loads(result.stdout)
        self.assertEqual(0, result.returncode, report["blockers"])
        self.assertIn("BI-ORDER", report["unchanged"])
