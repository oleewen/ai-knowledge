"""AC12 履约签收事实及跨方案交接。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance


class EventTests(unittest.TestCase):
    reports = inheritance.IdentityTests.reports

    def setUp(self):
        inheritance.IdentityTests.setUp(self)
        self.docs = self.fx.roots["business"] / "docs"
        self.system = self.fx.roots["system"] / "docs"
        self.fx.place([r for r in inheritance.federation.SAMPLES
                       if r[1] in ("BS-LOGISTICS", "BC-SHIPPING")])
        self.fact = dict(producer="BS-LOGISTICS", objects=["BO-ORDER"],
                         condition="signed", aggregation="all", impact="允许结算")
        self.publish()
        self.fx.place([("EVT", "EVT-SIGNED", "business", "system", "BC-SHIPPING")],
                      extras={"EVT-SIGNED": dict(source_ref="BE-ORDER-DONE")})

    def publish(self):
        self.fx.place([("BE", "BE-ORDER-DONE", "business", "business", None)],
                      extras={"BE-ORDER-DONE": dict(handoff_conditions=json.dumps(self.fact))})

    def query(self, *packages, consumers=None):
        from modules.knowledge.federation.business_events import query_event
        return query_event(self.docs, "BE-ORDER-DONE", consumers=consumers or [self.system],
                           order="O1", expected=["A", "B"],
                           reports=[("O1", "EVT-SIGNED", p, "signed") for p in packages]
                           + [("O2", "EVT-SIGNED", "B", "signed"),
                              ("O1", "EVT-SIGNED", "B", "pending"),
                              ("O1", "EVT-OTHER", "B", "signed")])

    def test_distinct_packages(self):
        for packages in (["A"], ["A", "A"], ["A", "C"]):
            result = self.query(*packages)
            self.assertEqual(["A"], result["confirmed"], result)
            self.assertFalse(result["established"])
        self.assertTrue(self.query("B", "A")["established"])

    def receive(self, name, **changes):
        bs, scn = "BS-" + name, "SCN-" + name
        receipt = dict(event="BE-ORDER-DONE", receiver=bs, **changes)
        self.fx.place([("BS", bs, "business", "enterprise", None),
                       ("SCN", scn, "business", "business", None)],
                      extras={scn: dict(handoff_conditions=json.dumps(receipt))})
        other = self.fx.base / name.lower()
        docs = other / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        (other / ".docsconfig").write_text((self.docs.parent / ".docsconfig").read_text().replace(
            "REPO_DIR=business", "REPO_DIR=" + name.lower()))
        (docs / "knowledge-links.yaml").write_bytes((self.docs / "knowledge-links.yaml").read_bytes())
        path = self.fx.paths[scn]
        dest = docs / path.relative_to(self.docs)
        dest.parent.mkdir(parents=True, exist_ok=True)
        path.rename(dest)
        return docs

    def test_reverse_and_offline(self):
        scope = [self.receive("SETTLE"), self.receive("AFTERSALE")]
        result = self.query(consumers=scope)
        self.assertEqual("PASS", result["status"], result)
        self.assertEqual("BS-LOGISTICS", result["producer"])
        self.assertEqual(["BO-ORDER"], result["objects"])
        self.assertCountEqual(["SCN-SETTLE", "SCN-AFTERSALE"], result["consumers"])
        self.assertEqual([], result["signals"])
        self.assertEqual(["EVT-SIGNED"], self.query()["signals"])

    def verify(self, error=None):
        for cli, code, report in self.reports("business"):
            with self.subTest(cli=cli):
                if error:
                    self.assertEqual(1, code)
                    self.assertIn(error, str(report))
                else:
                    self.assertIn(code, (0, 2), str(report)[-1200:])

    def test_handoff(self):
        topic = dict(owner="BS-LOGISTICS", receiver="BS-SETTLE", mapping={"region": "area"},
                     credential="签收回单", entry="全部签收", deadline="24h", acknowledgement="回执",
                     failure="超时退回", transfer="确认后移交", completion="结算方入账")
        self.fact["topics"] = {"pay": topic}
        self.publish()
        scope = [self.receive("SETTLE", topic="pay", confirmation="回执-1")]
        self.verify()
        result = self.query(consumers=scope)
        self.assertEqual("PASS", result["status"], result)
        self.assertEqual(topic, result["topics"]["pay"])
        self.assertEqual("回执-1", result["consumers"]["SCN-SETTLE"]["confirmation"])
        topic["owner"] = ["BS-LOGISTICS", "BS-SETTLE"]
        self.publish()
        self.verify("owner")
        topic["owner"] = "BS-LOGISTICS"
        del topic["credential"]
        self.publish()
        self.verify("credential")

    def test_archive(self):
        from modules.knowledge.instance import document
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        for eid, root in (("BE-ORDER-DONE", self.docs.parent), ("EVT-SIGNED", self.system.parent)):
            path = str(self.fx.paths[eid].relative_to(root))
            baseline, raw = document.snapshot(root, path)
            text = raw.decode()
            profile = parse_ontology_profile(text.replace("已核实。", "归档复核。"))
            body = text.split("---\n", 2)[2]
            preview = document.preview_body(text, 0, len(raw) - len(body.encode()),
                                            render_ontology_profile(profile))
            document.apply_preview(root, path, preview, baseline)
        self.assertTrue(self.query("A", "B")["established"])

    def test_fact_precedes_acknowledgement(self):
        self.fact["topics"] = {"return": dict(
            owner="BS-LOGISTICS", receiver="BS-AFTERSALE", mapping={"region": "area"},
            credential="回单", entry="签收", deadline="一天", acknowledgement="签字",
            failure="人工复核", transfer="签字时", completion="售后复核")}
        self.publish()
        scope = [self.system, self.receive("AFTERSALE", topic="wrong", confirmation="已签字")]
        result = self.query("A", "B", consumers=scope)
        self.assertIn("return 缺少接收确认", result["gaps"])
        self.assertTrue(result["established"])
        self.assertEqual("UNVERIFIED", result["status"])

    def test_offline_evidence(self):
        from modules.knowledge.federation.business_events import query_event
        self.fact["credential"] = "纸质签收单"
        self.publish()
        result = query_event(self.docs, "BE-ORDER-DONE", order="O1", expected=["A"],
                             reports=[("O1", "纸质签收单", "A", "signed")])
        self.assertTrue(result["established"])
        self.assertEqual([], result["signals"])

    def test_duplicate_owner(self):
        raw = json.dumps(self.fact)[:-1] + (
            ', "topics":{"pay":{"owner":"BS-A","owner":"BS-B","receiver":"BS-C",'
            '"mapping":{"region":"area"},"credential":"回单","entry":"签收",'
            '"deadline":"一天","acknowledgement":"签字","failure":"退回",'
            '"transfer":"签字后","completion":"入账"}}}')
        self.fx.place([("BE", "BE-ORDER-DONE", "business", "business", None)],
                      extras={"BE-ORDER-DONE": dict(handoff_conditions=raw)})
        self.verify("重复字段 owner")
