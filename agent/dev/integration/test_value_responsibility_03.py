"""D03 — 四层 Markdown 联邦的企业价值交付责任。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model_version_01 as federation  # noqa: E402


class ValueResponsibilityTests(unittest.TestCase):
    def setUp(self):
        self.case = federation.ModelVersionTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.fx = self.case.fx
        self.fx.place([("VC", "VC-ORDER", "business", "enterprise", None)],
                      extras={"VC-ORDER": {"responsibility_org": "交易中心"}},
                      rels={"VC-ORDER": "- children: VS-ORDER\n- children: VS-CROSS\n"})
        self.domestic = dict(trigger="买家", target="付款人", outcome="原路退款",
                             end_to_end_owner="国内组")
        self.place("VS-ORDER", self.domestic)
        self.place("VS-CROSS", dict(trigger="海外买家", target="持卡人", outcome="外币到账",
                                    end_to_end_owner="跨境组"))

    def place(self, sid, fields):
        self.fx.place([("VS", sid, "business", "enterprise", None)],
                      rels={sid: "- parent: VC-ORDER\n"}, extras={sid: fields})

    def query(self, *args):
        from modules.knowledge.ontology.query.value_responsibility import query
        return query(self.fx.roots["enterprise"], *args)

    def test_chain(self):
        for cli, code, report in self.case.reports("enterprise"):
            with self.subTest(cli=cli):
                self.assertIn(code, (0, 2), str(report)[:800])
        streams = self.query("VC-ORDER")["streams"]
        self.assertCountEqual([(s["id"], s["trigger"], s["receiver"], s["outcome"],
                                s["responsibility_org"]) for s in streams], [
            ("VS-ORDER", "买家", "付款人", "原路退款", "国内组"),
            ("VS-CROSS", "海外买家", "持卡人", "外币到账", "跨境组"),
        ])

    def test_rdf_distinguishes_chain_and_stream_owners(self):
        from rdflib import Literal
        from modules.knowledge.ontology.engine import graph, schema

        root = self.fx.roots["enterprise"]
        meta = schema.load_schema(schema.DEFAULT_SCHEMA_PATH)
        chain = graph.entity_iri(meta, "VC-ORDER")
        stream = graph.entity_iri(meta, "VS-ORDER")
        for field in ("end_to_end_owner", "responsibility_org", "responsible_org"):
            with self.subTest(field=field):
                self.place("VS-ORDER", {field: "国内组"})
                bundle = graph.build_graph_bundle({"repo_root": root, "doc_root": root / "docs"}, meta)
                data = bundle.asserted
                self.assertEqual([Literal("交易中心")], list(data.objects(chain, graph.AK.responsibility_org)))
                self.assertEqual([Literal("国内组")], list(data.objects(stream, graph.AK.end_to_end_owner)))
                self.assertFalse(list(data.objects(chain, graph.AK.end_to_end_owner)))

    def test_unique_stream_owner(self):
        for fields in ({}, {"end_to_end_owner": ["国内组", "跨境组"]},
                       {"end_to_end_owner": "国内组", "responsibility_org": "国内组"}):
            self.place("VS-ORDER", fields)
            for cli, code, report in self.case.reports("enterprise"):
                with self.subTest(cli=cli, fields=fields):
                    self.assertEqual(1, code)
                    self.assertIn("VS-ORDER 端到端责任组织必须唯一", str(report))

    def test_stage_reorder(self):
        review = dict(id="review", incremental_value="确认可退金额", entry_condition="已受理",
                      exit_condition="复核通过", handoff="转清算", required_ec=["EC-SETTLE"],
                      participants=["BU-RETAIL"], inputs=["退款申请"], outputs=["退款指令"])
        settle = dict(review, id="settle", incremental_value="到账", stage_owner="结算组")
        for order in ([review, settle], [settle, review]):
            self.place("VS-ORDER", dict(self.domestic, stages=json.dumps(order, ensure_ascii=False)))
            stage = self.query("VS-ORDER", "review")
            self.assertEqual({**review, "responsibility_org": None}, stage)

    def test_responsibilities_after_write(self):
        from modules.knowledge.instance import document
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile

        self.place("VS-ORDER", dict(self.domestic, stages=json.dumps([
            {"id": "review", "participants": ["BU-RETAIL"]},
            {"id": "settle", "stage_owner": "结算组"},
        ])))
        for eid in ("VC-ORDER", "VS-ORDER"):
            path = self.fx.paths[eid]
            root = self.fx.roots["enterprise"]
            relative = str(path.relative_to(root))
            baseline, raw = document.snapshot(root, relative)
            text = raw.decode()
            rendered = render_ontology_profile(parse_ontology_profile(text))
            body = text.split("---\n", 2)[2]
            preview = document.preview_body(text, 0, len(raw) - len(body.encode()), rendered)
            document.apply_preview(root, relative, preview, baseline)
        for cli, code, report in self.case.reports("enterprise"):
            with self.subTest(cli=cli):
                self.assertIn(code, (0, 2), str(report)[:800])
        for host, local, owner in (("VC-ORDER", None, "交易中心"), ("VS-ORDER", None, "国内组"),
                                   ("VS-ORDER", "settle", "结算组"), ("VS-ORDER", "review", None)):
            with self.subTest(host=host, local=local):
                self.assertEqual(owner, self.query(host, local)["responsibility_org"])

    def test_ambiguous_stage(self):
        self.place("VS-ORDER", dict(self.domestic, stages='[{"id":"check"},{"id":"check"}]'))
        with self.assertRaisesRegex(ValueError, "VS-ORDER.*check"):
            self.query("VS-ORDER", "check")

    def test_shared_ec_impact(self):
        for sid, owner in (("VS-ORDER", "国内组"), ("VS-CROSS", "跨境组")):
            self.place(sid, dict(end_to_end_owner=owner, stages=json.dumps([
                {"id": "review", "required_ec": ["EC-SETTLE"], "participants": ["BU-RETAIL"]},
                {"id": "notify", "required_ec": []},
            ])))
        self.assertCountEqual(self.query("EC-SETTLE")["affected_stages"], [
            {"value_chain": "VC-ORDER", "stream": "VS-ORDER", "stage": "review", "stream_owner": "国内组"},
            {"value_chain": "VC-ORDER", "stream": "VS-CROSS", "stage": "review", "stream_owner": "跨境组"},
        ])

        self.place("VS-ORDER", dict(self.domestic, stages=json.dumps([
            {"id": "review", "required_ec": []},
        ])))
        self.assertEqual(self.query("EC-SETTLE")["affected_stages"], [
            {"value_chain": "VC-ORDER", "stream": "VS-CROSS", "stage": "review", "stream_owner": "跨境组"},
        ])

    def test_incomplete_coverage_is_not_a_negative_answer(self):
        self.place("VS-ORDER", dict(self.domestic, stages=json.dumps([
            {"id": "review"}, {"id": "notify", "required_ec": [], "ec": ["EC-SETTLE"]},
        ])))
        impact = self.query("EC-SETTLE")
        self.assertEqual([], impact["affected_stages"])
        self.assertEqual("INCOMPLETE", impact["status"])
        self.assertIn("VS-ORDER/review", str(impact["gaps"]))
        self.assertIn("VS-CROSS", str(impact["gaps"]))

    def test_enterprise_value_examples(self):
        from modules.knowledge.ontology.query.value_responsibility import query

        root = Path(__file__).resolve().parents[3]
        source = {"repo_root": root, "doc_root": root / "enterprise"}
        chain = query(source, "VC-EXAMPLE")
        self.assertEqual("交易中心", chain["responsibility_org"])
        self.assertCountEqual([s["id"] for s in chain["streams"]], ["VS-PURCHASE", "VS-CANCEL"])
        self.assertEqual("履约组", query(source, "VS-PURCHASE")["responsibility_org"])
        self.assertEqual("售后组", query(source, "VS-CANCEL")["responsibility_org"])
        self.assertEqual(query(source, "VS-PURCHASE", "confirm"), {
            "id": "confirm", "participants": ["买家", "订单专员"], "responsibility_org": "订单组",
            "inputs": ["购买请求"], "outputs": ["已确认订单"], "incremental_value": "锁定可交付商品",
            "entry_condition": "买家提交订单", "exit_condition": "库存已锁定",
            "handoff": "仓配组接收已确认订单", "required_ec": ["EC-EXAMPLE"],
        })
        impact = query(source, "EC-EXAMPLE")
        self.assertEqual("PASS", impact["status"], impact)
        self.assertCountEqual([(s["stream"], s["stage"]) for s in impact["affected_stages"]],
                              [("VS-PURCHASE", "confirm"), ("VS-CANCEL", "cancel")])

    def test_unread_stream_cannot_establish_complete_coverage(self):
        self.place("VS-ORDER", dict(self.domestic, stages='[{"id":"review","required_ec":[]}]'))
        self.place("VS-CROSS", dict(self.domestic, stages='[{"id":"review","required_ec":[]}]'))
        for children in (
            "- children: VS-ORDER\n- children: VS-CROSS\n- children: VS-MISSING\n",
            "- children:\n  - VS-ORDER\n  - VS-CROSS\n  - [VS-MISSING](VS-MISSING.md)\n",
        ):
            with self.subTest(children=children):
                self.fx.place([("VC", "VC-ORDER", "business", "enterprise", None)],
                              extras={"VC-ORDER": {"responsibility_org": "交易中心"}},
                              rels={"VC-ORDER": children})
                impact = self.query("EC-SETTLE")
                self.assertEqual("INCOMPLETE", impact["status"])
                self.assertIn("VS-MISSING", str(impact["gaps"]))

    def test_only_required_ec_establishes_stage_dependencies(self):
        self.place("VS-CROSS", dict(self.domestic, stages='[{"id":"notify","required_ec":[]}]'))
        for legacy in ("ec", "required_ec_ids"):
            stage = {"id": "review", legacy: ["EC-OLD"]}
            for fields, status in (({}, "INCOMPLETE"), ({"required_ec": []}, "PASS")):
                with self.subTest(legacy=legacy, fields=fields):
                    self.place("VS-ORDER", dict(self.domestic, stages=json.dumps([stage | fields])))
                    chain = self.query("VC-ORDER")
                    impact = self.query("EC-OLD")
                    self.assertEqual(fields.get("required_ec"), self.query("VS-ORDER", "review")["required_ec"])
                    self.assertEqual(status, chain["status"])
                    self.assertEqual(status, impact["status"])
                    self.assertEqual(chain["gaps"], impact["gaps"])
                    self.assertEqual([], impact["affected_stages"])
