"""AC06 交易到履约，使用真实四层联邦 Markdown。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance


class HandoffTests(unittest.TestCase):
    setUp = inheritance.IdentityTests.setUp
    reports = inheritance.IdentityTests.reports
    declare = inheritance.IdentityTests.declare

    def prepare(self, extra=(), mapping=None, rules=()):
        self.source = self.fx.roots["business"] / "docs"
        self.target = self.fx.roots["application"] / "docs"
        self.declare("BI-ORDER", [
            dict(id="region", semantics="配送区域", required=True, value_sources=["explicit"]),
            dict(id="channel", semantics="销售渠道", required=False, value_sources=["explicit"])])
        self.fx.place([("BI", "BI-FF", "business", "enterprise", None)],
                      extras={"BI-FF": {
                          "dimensions": json.dumps([
                              dict(id="area", semantics="配送区域", required=True,
                                   value_sources=["handoff_context"]),
                              dict(id="channel", semantics="物流渠道", required=False,
                                   value_sources=["handoff_context"]), *extra]),
                          "combination_constraints": json.dumps(rules),
                          "dimension_mapping": json.dumps({"BI-ORDER": mapping or {"region": "area"}})}})

    def transfer(self, **kwargs):
        from modules.knowledge.federation.identity_handoff import query_handoff
        return query_handoff(self.source, "BI-ORDER", self.target, "BI-FF",
                             values=dict(region="CN", channel="shop"),
                             sources=dict(region="explicit", channel="explicit"), **kwargs)

    def test_mapping(self):
        self.prepare()
        result = self.transfer()
        self.assertEqual("PASS", result["status"])
        self.assertEqual({"area": "CN"}, result["values"])
        self.assertEqual({"channel": "shop"}, result["retained_context"])
        self.assertEqual({"area": "region"}, result["mapped_from"])

    def warehouse(self, kinds, rules=()):
        self.prepare()
        self.fx.place([r for r in inheritance.federation.SAMPLES if r[0] in ("BS", "PL", "PD", "SYS")],
                      rels={"PL-ORDER": "- parent: BS-LOGISTICS\n",
                            "PD-ORDER": "- parent: PL-ORDER\n",
                            "SYS-FF": "- implements_to: PD-ORDER\n"},
                      extras={"SYS-FF": {
                          "identity_contract": "BI-FF",
                          "dimensions": json.dumps([dict(
                              id="warehouse", semantics="仓库类型", required=True,
                              value_sources=kinds, lookup=["BO-ORDER", "storage"],
                              derive={"field": "mode", "cases": {"import": "bonded"}})]),
                          "combination_constraints": json.dumps(rules)}})

    def test_order(self):
        from modules.knowledge.federation.identity_contract import query_identity
        self.warehouse(["business_object_lookup"])
        result = self.transfer(objects={"BO-ORDER": {"storage": "bonded"}})
        self.assertEqual("PASS", result["status"])
        self.assertEqual({"area": "CN", "warehouse": "bonded"}, result["values"])
        self.assertEqual("business_object_lookup", result["value_sources"]["warehouse"])
        expected = query_identity(self.target, "BI-FF", values=dict(area="CN", warehouse="bonded"),
                                  sources=dict(area="handoff_context", warehouse="business_object_lookup"))
        self.assertEqual(expected["value_key"], result["value_key"])

    def test_sources(self):
        for kind, evidence in [
            ("explicit", dict(explicit={"warehouse": "bonded"})),
            ("handoff_context", dict(context={"warehouse": "bonded"})),
            ("deterministic_rule", dict(facts={"mode": "import"})),
        ]:
            with self.subTest(kind=kind):
                self.warehouse([kind])
                result = self.transfer(**evidence)
                self.assertEqual("PASS", result["status"])
                self.assertEqual("bonded", result["values"]["warehouse"])
                self.assertEqual(kind, result["value_sources"]["warehouse"])
                self.warehouse([kind], [{"if": "area", "forbids": "warehouse"}])
                self.assertEqual("FAIL", self.transfer(**evidence)["status"])
        self.warehouse(["business_object_lookup"])
        self.assertEqual("FAIL", self.transfer(explicit={"warehouse": "bonded"})["status"])
        self.warehouse(["explicit", "handoff_context"])
        conflict = self.transfer(explicit={"warehouse": "local"}, context={"warehouse": "bonded"})
        self.assertEqual("FAIL", conflict["status"])
        self.assertIn("warehouse", str(conflict["errors"]))

    def test_missing(self):
        from modules.knowledge.federation.identity_contract import query_identity
        self.warehouse(["business_object_lookup", "deterministic_rule"])
        before = query_identity(self.source, "BI-ORDER")
        for evidence in ({"objects": {"BO-ORDER": {}}}, {"facts": {"mode": "unknown"}}):
            result = self.transfer(**evidence)
            self.assertEqual("UNVERIFIED", result["status"])
            self.assertEqual(["warehouse"], result["missing"])
            self.assertIsNone(result["value_key"])
            self.assertFalse(result["default_policy_used"])
            self.assertFalse(result["input_obligation_changed"])
        self.assertEqual(before, query_identity(self.source, "BI-ORDER"))

    def test_validation(self):
        self.prepare(mapping={"channel": "channel"})
        with self.assertRaisesRegex(ValueError, "channel.*语义"):
            self.transfer()
        for cli, code, report in self.reports("enterprise"):
            with self.subTest(cli=cli):
                self.assertEqual(1, code)
                self.assertIn("channel", str(report))
                self.assertIn("语义", str(report))

    def test_recheck(self):
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        from modules.knowledge.federation.identity_handoff import handoff_consumers
        self.warehouse(["business_object_lookup"])
        order = {"BO-ORDER": {"storage": "bonded"}}
        before = self.transfer(objects=order)
        enterprise = self.fx.roots["enterprise"] / "docs"
        for host in ("BI-ORDER", "BI-FF", "SYS-FF"):
            path = self.fx.paths[host]
            text = path.read_text()
            path.write_text(render_ontology_profile(parse_ontology_profile(text)) +
                            text.split("---", 2)[2])
        self.assertEqual(before, self.transfer(objects=order))
        self.assertEqual({"BI-FF": "area"}, handoff_consumers(enterprise, "BI-ORDER", "region"))
        self.assertEqual({}, handoff_consumers(enterprise, "BI-ORDER", "channel"))
        for layer in ("enterprise", "system"):
            for cli, code, report in self.reports(layer):
                with self.subTest(cli=cli, layer=layer):
                    self.assertIn(code, (0, 2), str(report)[:500])

    def test_invalid_rule(self):
        self.prepare(extra=[dict(id="warehouse", semantics="仓库类型", required=True,
                                 value_sources=["deterministic_rule"], derive={"field": "mode"})])
        with self.assertRaisesRegex(ValueError, "warehouse.*derive"):
            self.transfer(facts={"mode": "import"})
