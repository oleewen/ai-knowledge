"""AC05 在四层逻辑库上验证业务身份。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model_version_01 as federation


class IdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        hosts = {"BI-ORDER", "BO-ORDER", "AC-ETA"}
        self.fx = federation.FourLayerFixture(
            tmp.name, samples=[r for r in federation.SAMPLES if r[1] in hosts])
        self.fx.place([r for r in federation.SAMPLES if r[0] in ("APP", "MS", "AC", "BC")],
                      rels={"APP-FF": "- implemented_by: APP-FF/MS-PARCEL\n",
                            "APP-FF/MS-PARCEL": "- implements_to: APP-FF\n- implemented_by: AC-ETA\n- maps_to: BC-SHIPPING\n",
                            "AC-ETA": "- implements_to: APP-FF/MS-PARCEL\n",
                            "BC-SHIPPING": "- mapped_by: APP-FF/MS-PARCEL\n"})
        for parent, child in zip(federation.LAYERS, federation.LAYERS[1:]):
            (self.fx.roots[child] / "docs/knowledge-links.yaml").write_text(
                f"links:\n  - type: parent\n    name: {parent}\n"
                f"    repository: https://github.com/test/{parent}.git\n"
                f"    path: ${{WORK_SPACE}}/{parent}\n    dir: docs\n")

    reports = federation.ModelVersionTests.reports

    def declare(self, host, dimensions, constraints=()):
        fields = {"dimensions": json.dumps(dimensions),
                  "combination_constraints": json.dumps(constraints)}
        if host == "BO-ORDER":
            fields["main_definition_bs"] = "BS-LOGISTICS"
        if host != "BI-ORDER":
            fields["identity_contract"] = "BI-ORDER"
        relations = {}
        if host == "SYS-FF":
            self.fx.place([r for r in federation.SAMPLES if r[0] in ("BS", "PL", "PD")],
                          rels={"PL-ORDER": "- parent: BS-LOGISTICS\n",
                                "PD-ORDER": "- parent: PL-ORDER\n"})
            relations[host] = "- implements_to: PD-ORDER\n"
        self.fx.place([r for r in federation.SAMPLES if r[1] == host],
                      rels=relations, extras={host: fields})

    def chain(self):
        self.declare("BI-ORDER", [
            dict(id="region", semantics="配送区域", required=True, value_sources=["explicit"]),
            dict(id="customer", semantics="客户类型", required=False, value_sources=["handoff_context"])])
        self.declare("BO-ORDER", [dict(id="customer", required=True, value_sources=["handoff_context"])])
        self.declare("SYS-FF", [dict(id="warehouse", semantics="仓库类型", required=True,
                                     value_sources=["business_object_lookup"])])

    def query(self, layer="application", **kwargs):
        from modules.knowledge.federation.identity_contract import query_identity
        return query_identity(self.fx.roots[layer] / "docs", "BI-ORDER", **kwargs)

    def test_chain(self):
        self.chain()
        self.assertFalse(self.query("enterprise")["dimensions"]["customer"]["required"])
        self.assertTrue(self.query("business")["dimensions"]["customer"]["required"])
        for layer in ("system", "application"):
            dims = self.query(layer)["dimensions"]
            self.assertEqual({"region", "customer", "warehouse"}, set(dims))
            self.assertTrue(all(d["required"] for d in dims.values()))
            self.assertEqual("配送区域", dims["region"]["semantics"])

    def test_conflicts(self):
        self.chain()
        parent = self.query("business")
        for layer, host, change, reason in (
            ("system", "SYS-FF", dict(deleted=True), "删除"),
            ("system", "SYS-FF", dict(required=False), "降级"),
            ("system", "SYS-FF", dict(semantics="结算币种"), "语义"),
        ):
            self.declare(host, [dict(id="region", **change)])
            with self.assertRaisesRegex(ValueError, f"{layer}.*region.*{reason}"):
                self.query()
            self.assertEqual(parent, self.query("business"))
            for cli, code, report in self.reports(layer):
                with self.subTest(cli=cli, reason=reason):
                    self.assertEqual(1, code)
                    self.assertIn(f"{layer} region 禁止{reason}" if reason != "语义"
                                  else "system region 禁止改写继承维度语义", str(report))

    def test_sources(self):
        self.chain()
        for sources in ([], ["guess"]):
            self.declare("SYS-FF", [dict(id="warehouse", semantics="仓库类型",
                                         required=True, value_sources=sources)])
            with self.assertRaisesRegex(ValueError, "system warehouse.*来源"):
                self.query()

    def test_values(self):
        self.chain()
        self.declare("APP-FF/MS-PARCEL/AS-ETA", [
            dict(id="address", semantics="地址", required=False, value_sources=["explicit"]),
            dict(id="pickup", semantics="自提点", required=False, value_sources=["explicit"]),
            dict(id="delivery", semantics="配送点", required=False, value_sources=["explicit"])],
            [{"if": "pickup", "forbids": "delivery"}, {"when": "delivery", "requires": "address"}])
        values = dict(region="CN", customer="B2B", warehouse="bonded")
        sources = dict(region="explicit", customer="handoff_context", warehouse="business_object_lookup")
        before = set(self.fx.base.rglob("*"))
        result = self.query(values=values, sources=sources)
        self.assertEqual("PASS", result["status"])
        self.assertTrue(result["value_key"])
        self.assertEqual(result["value_key"], self.query(
            values=dict(reversed(values.items())), sources=sources)["value_key"])
        self.assertNotEqual(result["value_key"], self.query(
            values=dict(values, region="EU"), sources=sources)["value_key"])
        for extra, reason in ((dict(delivery="A"), "未满足"),
                              (dict(pickup="B", delivery="A"), "互斥")):
            bad = self.query(values={**values, **extra},
                             sources={**sources, **dict.fromkeys(extra, "explicit")})
            self.assertIn(reason, str(bad["errors"]))
            self.assertEqual("FAIL", bad["status"])
        self.assertEqual("FAIL", self.query(values=values, sources=dict(sources, region="guess"))["status"])
        self.assertEqual("UNVERIFIED", self.query(values=values, sources={})["status"])
        self.assertEqual(before, set(self.fx.base.rglob("*")))

    def test_round_trip(self):
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.chain()
        expected = self.query()
        for source in expected["sources"]:
            path = Path(source)
            text = path.read_text()
            path.write_text(render_ontology_profile(parse_ontology_profile(text)) +
                            text.split("---", 2)[2])
        self.assertEqual(expected, self.query())
        for layer in federation.LAYERS:
            for cli, code, report in self.reports(layer):
                with self.subTest(layer=layer, cli=cli):
                    self.assertIn(code, (0, 2), str(report)[:400])

    def test_invalid_delta(self):
        self.chain()
        for change in (dict(semantics=""), dict(value_sources=["explicit", "handoff_context"])):
            self.declare("APP-FF/MS-PARCEL/AS-ETA", [dict(id="region", **change)])
            with self.assertRaisesRegex(ValueError, "application region"):
                self.query()
