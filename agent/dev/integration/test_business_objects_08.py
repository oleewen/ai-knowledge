"""D07 交易订单、售后与履约的四层联邦验收。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance


class ObjectTests(unittest.TestCase):
    reports = inheritance.IdentityTests.reports

    def setUp(self):
        inheritance.IdentityTests.setUp(self)
        self.root = self.fx.roots["business"]
        for bs in ("BS-TRADE", "BS-RETURN", "BS-SHIP"):
            self.fx.place([("BS", bs, "business", "enterprise", None)])

    def put(self, eid="BO-ORDER", owner="BS-TRADE", refs="", **fields):
        if owner:
            fields["main_definition_bs"] = owner
        self.fx.place([("BO", eid, "business", "business", None)], rels={eid: refs},
                      extras={eid: {k: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v
                                    for k, v in fields.items()}})

    def verify(self, problem=None):
        for cli, code, report in self.reports("business"):
            with self.subTest(cli=cli, problem=problem):
                if problem:
                    self.assertEqual(1, code)
                    self.assertIn(problem, str(report))
                else:
                    self.assertIn(code, (0, 2), str(report)[-1000:])

    def test_unique_owner(self):
        for owner in (None, "BS-TRADE,BS-RETURN"):
            self.put(owner=owner, shared_bo=True)
            self.verify("唯一主定义 BS")
        self.put(shared_bo=True)
        self.verify()

    def order(self, **extension):
        self.put(shared_bo=True, attributes=[dict(id="total", meaning="总金额")],
                 states=[dict(id="paid", meaning="已付款")],
                 local_extensions=[dict(bs="BS-RETURN", **extension)])

    def test_extension(self):
        self.order(attributes=[dict(id="reason")], states=[dict(id="review")])
        self.verify()
        for field, key in (("attributes", "total"), ("states", "paid")):
            self.order(**{field: [dict(id=key, meaning="已退货")]})
            self.verify("不得覆盖公共" + field)
        self.order(identity_fields="refund_no")
        self.verify("不得覆盖公共身份")

    def query(self, eid):
        from modules.knowledge.federation.business_objects import query_object
        return query_object(self.root / "docs", eid)

    def test_lifecycle(self):
        self.order(states=[dict(id="review")])
        self.put("BO-RETURN", "BS-RETURN", "- maps_to: BO-ORDER\n",
                 identity_fields="return_no", states=[dict(id="requested")])
        states = [dict(id="packed"), dict(id="sent")]
        transition = {"id": "ship", "from": "packed", "to": "sent"}
        for order in (states, states[::-1]):
            self.put("BO-SHIP", "BS-SHIP", "- maps_to: BO-ORDER\n",
                     independent_lifecycle=True, identity_fields="shipment_no",
                     states=order, transitions=[transition], completion_rules="承运人签收")
            self.verify()
            result = self.query("BO-SHIP")
            self.assertEqual("PASS", result["status"])
            self.assertTrue(result["independent_lifecycle"])
            self.assertEqual("shipment_no", result["identity_fields"])
            self.assertCountEqual(states, result["states"])
            self.assertEqual([transition], result["transitions"])
            self.assertEqual("承运人签收", result["completion_rules"])
            self.assertEqual(["BO-ORDER"], result["references"])
            self.assertCountEqual(["BO-SHIP", "BO-RETURN"], self.query("BO-ORDER")["consumers"])

    def test_invalid_lifecycle(self):
        self.put(states=[dict(id="paid"), dict(id="paid")])
        self.verify("唯一稳定标识")
        transition = {"from": "paid", "to": "closed"}
        self.put(states=[dict(id="paid")], transitions=[transition])
        self.verify("唯一稳定标识")
        self.put(states=[dict(id="paid")], transitions=[dict(transition, id="close")])
        self.verify("未知状态")

    def test_manual(self):
        self.put("BO-PAPER", attributes=[dict(id="seal", meaning="印章编号")])
        self.verify()
        result = self.query("BO-PAPER")
        self.assertEqual("PASS", result["status"])
        self.assertEqual({"seal": "印章编号"}, result["dictionary"])
        self.order(attributes=[dict(id="reason", meaning="退货原因")], states=[dict(id="review")])
        result = self.query("BO-ORDER")
        self.assertEqual({"total": "总金额"}, result["dictionary"])
        self.assertEqual([dict(bs="BS-RETURN", attributes=[dict(id="reason", meaning="退货原因")],
                               states=[dict(id="review")])], result["extensions"])

    def test_recheck(self):
        from modules.knowledge.instance import document
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.order(states=[dict(id="review")])
        self.put("BO-RETURN", "BS-RETURN", "- maps_to: BO-ORDER\n")
        before = self.query("BO-ORDER")
        path = str(self.fx.paths["BO-ORDER"].relative_to(self.root))
        baseline, raw = document.snapshot(self.root, path)
        profile = parse_ontology_profile(raw.decode().replace("总金额", "含税金额"))
        body = raw.decode().split("---\n", 2)[2]
        preview = document.preview_body(raw.decode(), 0, len(raw) - len(body.encode()),
                                        render_ontology_profile(profile))
        document.apply_preview(self.root, path, preview, baseline)
        self.assertEqual(dict(before, dictionary={"total": "含税金额"}), self.query("BO-ORDER"))
        self.assertNotIn("含税金额", self.fx.paths["BO-RETURN"].read_text())
        self.assertEqual(["BO-ORDER"], self.query("BO-RETURN")["references"])
        self.verify()

    def test_dependency(self):
        from modules.knowledge.federation.business_objects import query_object
        self.order(states=[dict(id="review")])
        self.put("BO-RETURN", "BS-RETURN", "- maps_to: BO-ORDER\n")
        other = self.fx.base / "returns"
        docs = other / "docs"
        docs.mkdir(parents=True)
        (other / ".docsconfig").write_text((self.root / ".docsconfig").read_text().replace(
            "REPO_DIR=business", "REPO_DIR=returns"))
        links = (self.root / "docs/knowledge-links.yaml").read_text()
        (docs / "knowledge-links.yaml").write_text(
            links + "  - type: dependency\n    name: trade\n"
            "    repository: https://github.com/test/business.git\n"
            "    path: ${WORK_SPACE}/business\n    dir: docs\n"
            "    target_layer: business\n    entity_ids: [BO-ORDER]\n")
        path = self.fx.paths["BO-RETURN"]
        dest = other / path.relative_to(self.root)
        dest.parent.mkdir(parents=True)
        path.rename(dest)
        self.assertEqual(["BO-ORDER"], query_object(docs, "BO-RETURN")["references"])
        result = query_object(self.root / "docs", "BO-ORDER", consumers=[docs])
        self.assertEqual(["BO-RETURN"], result["consumers"])
        self.assertEqual("BS-TRADE", result["main_definition_bs"])
        self.root.rename(self.fx.base / "offline")
        unknown = query_object(docs, "BO-ORDER")
        self.assertEqual("UNVERIFIED", unknown["status"])
        self.assertIn("不可读", str(unknown["gaps"]))
        self.assertEqual("UNVERIFIED", query_object(docs, "BO-RETURN")["status"])

    def test_multiple_owners_array(self):
        self.fx.place([("BO", "BO-ORDER", "business", "business", None)],
                      extras={"BO-ORDER": {"main_definition_bs": ["BS-TRADE", "BS-SHIP"]}})
        self.verify("唯一主定义 BS")

    def test_incomplete_reverse_scope(self):
        from modules.knowledge.federation.business_objects import query_object
        self.order(states=[dict(id="review")])
        missing = self.fx.base / "unavailable" / "docs"
        result = query_object(self.root / "docs", "BO-ORDER", consumers=[missing])
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn("unavailable", str(result["gaps"]))
        self.assertEqual("BS-TRADE", result["main_definition_bs"])
        self.put(owner="BS-ABSENT")
        self.assertEqual("UNVERIFIED", self.query("BO-ORDER")["status"])
