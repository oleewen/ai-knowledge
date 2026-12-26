"""AC11 客户与交易共库，四层联邦公开入口。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance


class DataOwnershipTests(unittest.TestCase):
    reports = inheritance.IdentityTests.reports

    def setUp(self):
        inheritance.IdentityTests.setUp(self)
        self.docs = self.fx.roots["system"] / "docs"
        self.fx.place([("BS", "BS-LOGISTICS", "business", "enterprise", None),
                       ("DD", "DD-CUSTOMER", "data", "system", None),
                       ("DD", "DD-ORDER", "data", "system", None),
                       ("DS", "DS-REPLICA", "data", "system", "DD-ORDER"),
                       ("DS", "DS-SHARED", "data", "system", "DD-ORDER")], rels={"DS-REPLICA": "- implemented_by: ENT-CUSTOMER\n", "DD-ORDER": "- maps_to: BO-ORDER\n"})
        self.groups = {"phone": dict(authoritative_source="CRM", writers=["客服"], consumers=["配送"]),
                       "level": dict(authoritative_source="会员中心", writers=["运营"], consumers=["营销"])}
        self.entity("ENT-CUSTOMER", "DD-CUSTOMER", self.groups)
        self.entity("ENT-ORDER", "DD-ORDER", {"total": dict(
            authoritative_source="交易", writers=["结算"], consumers=["财务"])})

    def entity(self, eid, dd, groups):
        self.fx.place([("ENT", eid, "data", "system", "DD-ORDER/DS-SHARED")],
                      rels={eid: "- implements_to: DS-REPLICA\n" if eid == "ENT-CUSTOMER" else ""},
                      extras={eid: dict(business_object_ref="BO-ORDER", data_domain_ref=dd,
                                        store_ref="DS-SHARED", attribute_group=json.dumps(groups),
                                        projection_kind="query")})

    def verify(self, layer, error=None):
        for cli, code, report in self.reports(layer):
            with self.subTest(cli=cli):
                if error:
                    self.assertEqual(1, code)
                    self.assertIn(error, str(report))
                else:
                    self.assertIn(code, (0, 2), str(report)[-1800:])

    def query(self, *consumers):
        from modules.knowledge.federation.data_ownership import query_lineage
        return query_lineage(self.fx.roots["business"] / "docs", "BO-ORDER",
                             consumers=consumers or [self.docs])

    def test_shared_store(self):
        self.verify("system")
        result = self.query()
        self.assertEqual("PASS", result["status"], result)
        rows = result["entities"]
        for eid, dd in (("ENT-CUSTOMER", "DD-CUSTOMER"), ("ENT-ORDER", "DD-ORDER")):
            self.assertEqual(dd, rows[eid]["domain"])
            self.assertIn("DS-SHARED", rows[eid]["stores"])
            self.assertEqual(str(self.docs), rows[eid]["main_library"])
        self.assertEqual("DD-ORDER", result["primary_domain"])
        self.assertEqual(["DS-REPLICA", "DS-SHARED"], result["domain_stores"]["DD-CUSTOMER"])
        self.assertEqual(["DS-SHARED"], result["domain_stores"]["DD-ORDER"])
        self.assertEqual(self.groups, rows["ENT-CUSTOMER"]["groups"])

    def test_incomplete_group(self):
        del self.groups["phone"]["writers"]
        self.entity("ENT-CUSTOMER", "DD-CUSTOMER", self.groups)
        self.verify("system", "phone 缺少 writers")
        result = self.query()
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn("ENT-CUSTOMER", str(result["gaps"]))

    def test_domain_and_physical_evidence(self):
        self.fx.place([("DE", "DE-ORDER", "business", "application", None),
                       ("TBL", "TBL-ORDER", "data", "application", "ENT-ORDER")],
                      extras={"DE-ORDER": dict(business_object_ref="BO-ORDER"),
                              "TBL-ORDER": dict(projection_target="ENT-ORDER")})
        result = self.query(self.docs, self.fx.roots["application"] / "docs")
        self.assertEqual("PASS", result["status"], result)
        self.assertEqual(["DE-ORDER"], result["models"])
        self.assertEqual("DD-ORDER", result["entities"]["ENT-ORDER"]["domain"])
        self.assertEqual(["TBL-ORDER"], list(result["entities"]["ENT-ORDER"]["physical"]))
        self.assertFalse(result["entities"]["ENT-CUSTOMER"]["physical"])

    def test_projection(self):
        ms = "APP-FF/MS-PARCEL"
        service = ms + "/AS-ETA"
        api = ms + "/API-ETA"
        fields = {"mobile": "ENT-CUSTOMER.phone", "amount": "ENT-ORDER.total"}
        self.fx.place([r for r in inheritance.federation.SAMPLES if r[0] in ("AC", "AS", "API")] + [
            ("VO", "VO-CONTACT", "business", "application", None),
            ("TBL", "TBL-PHONE", "data", "application", "ENT-CUSTOMER"),
            ("TBL", "TBL-WIDE", "data", "application", "ENT-CUSTOMER"),
            ("PDS", "PDS-SNAPSHOT", "data", "application", "ENT-CUSTOMER"),
            ("TBL", "TBL-TMP", "data", "application", "ENT-ORDER")],
            rels={"AC-ETA": f"- implements_to: {ms}\n",
                  service: f"- implements_to: {ms}\n- implements_to: AC-ETA\n- implemented_by: {api}\n",
                  api: f"- implements_to: {ms}\n- implements_to: {service}\n",
                  "TBL-WIDE": "- implements_to: ENT-ORDER\n- implements_to: ENT-CUSTOMER\n",
                  "PDS-SNAPSHOT": "- implements_to: ENT-ORDER\n- implements_to: ENT-CUSTOMER\n"},
            extras={"VO-CONTACT": dict(business_object_ref="BO-ORDER"),
                    "AC-ETA": dict(data_evidence=["read:ENT-CUSTOMER", "read:ENT-ORDER", "write:ENT-ORDER"]),
                    service: dict(data_evidence=["read:TBL-PHONE", "write:PDS-SNAPSHOT"]),
                    "TBL-PHONE": dict(projection_target="ENT-CUSTOMER"),
                    "TBL-TMP": dict(exemption_reason="技术临时迁移表"),
                    "TBL-WIDE": dict(field_evidence=json.dumps(fields)),
                    "PDS-SNAPSHOT": dict(projection_kind="snapshot")})
        result = self.query(self.docs, self.fx.roots["application"] / "docs")
        self.assertEqual("PASS", result["status"], result)
        self.assertEqual(["VO-CONTACT"], result["models"])
        rows = result["entities"]
        self.assertEqual("query", rows["ENT-CUSTOMER"]["projection"])
        self.assertCountEqual(["TBL-WIDE", "PDS-SNAPSHOT", "TBL-PHONE"], rows["ENT-CUSTOMER"]["physical"])
        self.assertCountEqual(["TBL-WIDE", "PDS-SNAPSHOT"], rows["ENT-ORDER"]["physical"])
        self.assertEqual(fields, result["fields"]["TBL-WIDE"])
        self.assertEqual([service], rows["ENT-CUSTOMER"]["physical"]["TBL-PHONE"]["read"])
        self.assertEqual(["write:ENT-CUSTOMER"], result["access"][service]["AC-ETA"]["unexpected"])
        self.assertEqual(["read:ENT-ORDER"], result["access"][service]["AC-ETA"]["missing"])
        self.assertIn("TBL-TMP", result["exemptions"])
        for cli, run in self.fx.three_paths("application").items():
            self.assertIn(run.returncode, (0, 2), (cli, run.stdout[-1200:]))

    def split(self):
        other = self.fx.base / "delivery"
        docs = other / "docs"
        docs.mkdir(parents=True)
        (other / ".docsconfig").write_text((self.docs.parent / ".docsconfig").read_text().replace(
            "REPO_DIR=system", "REPO_DIR=delivery"))
        links = (self.docs / "knowledge-links.yaml").read_text()
        (docs / "knowledge-links.yaml").write_text(
            links + "  - type: dependency\n    name: customer\n"
            "    repository: https://github.com/test/system.git\n"
            "    path: ${WORK_SPACE}/system\n    dir: docs\n"
            "    target_layer: system\n    entity_ids: [DD-CUSTOMER, DS-SHARED, DS-REPLICA]\n")
        self.fx.place([("SYS", "SYS-DELIVERY", "application", "system", None)])
        self.entity("ENT-DELIVERY", "DD-CUSTOMER", self.groups)
        for eid in ("SYS-DELIVERY", "ENT-DELIVERY"):
            path = self.fx.paths[eid]
            dest = docs / path.relative_to(self.docs)
            dest.parent.mkdir(parents=True, exist_ok=True)
            path.rename(dest)
        return docs

    def test_split(self):
        before = self.query()["entities"]["ENT-CUSTOMER"]
        other = self.split()
        result = self.query(self.docs, other)
        self.assertEqual("PASS", result["status"], result)
        for eid in ("ENT-CUSTOMER", "ENT-DELIVERY"):
            self.assertEqual(before["domain"], result["entities"][eid]["domain"])
            self.assertEqual(str(self.docs), result["entities"][eid]["main_library"])
        self.docs.parent.rename(self.fx.base / "offline")
        result = self.query(other)
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn("DD-CUSTOMER", str(result["gaps"]))
        self.assertIsNone(result["entities"]["ENT-DELIVERY"]["main_library"])
        self.assertEqual(["ENT-DELIVERY"], result["unknown_domains"]["DD-CUSTOMER"])

    def test_conflicting_domain(self):
        other = self.split()
        path = self.fx.paths["DD-CUSTOMER"]
        dest = other / path.relative_to(self.docs)
        dest.parent.mkdir(parents=True)
        dest.write_bytes(path.read_bytes())
        result = self.query(other, self.docs)
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn("DD-CUSTOMER 重复主定义", str(result["gaps"]))
        self.assertIsNone(result["entities"]["ENT-DELIVERY"]["main_library"])
        self.assertIsNone(result["entities"]["ENT-CUSTOMER"]["main_library"])

    def test_archive_recheck(self):
        from modules.knowledge.instance import document
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        root = self.docs.parent
        path = str(self.fx.paths["ENT-CUSTOMER"].relative_to(root))
        baseline, raw = document.snapshot(root, path)
        text = raw.decode()
        profile = parse_ontology_profile(text.replace("CRM", "CRM2"))
        body = text.split("---\n", 2)[2]
        preview = document.preview_body(text, 0, len(raw) - len(body.encode()),
                                        render_ontology_profile(profile))
        document.apply_preview(root, path, preview, baseline)
        row = self.query()["entities"]["ENT-CUSTOMER"]
        self.assertEqual("CRM2", row["groups"]["phone"]["authoritative_source"])
        self.assertEqual("DD-CUSTOMER", row["domain"])
        self.assertEqual("query", row["projection"])

    def test_domain_impact(self):
        from modules.knowledge.federation.data_ownership import query_lineage
        other = self.split()
        result = query_lineage(self.docs, "DD-CUSTOMER", consumers=[other])
        self.assertEqual("PASS", result["status"], result)
        self.assertCountEqual(["ENT-CUSTOMER", "ENT-DELIVERY"], result["entities"])
        self.assertEqual(["配送"], result["entities"]["ENT-DELIVERY"]["groups"]["phone"]["consumers"])
        self.assertEqual(str(other), result["entities"]["ENT-DELIVERY"]["library"])

    def test_missing_scope(self):
        missing = self.fx.base / "missing/docs"
        result = self.query(self.docs, missing)
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn(str(missing), str(result["gaps"]))
        self.assertIn("ENT-CUSTOMER", result["entities"])

    def test_ambiguous_reference(self):
        self.entity("ENT-CUSTOMER", ["DD-ORDER", "DD-CUSTOMER"], self.groups)
        self.verify("system", "data_domain_ref 必须")

    def test_primary_domains(self):
        customer = ("DD", "DD-CUSTOMER", "data", "system", None)
        self.fx.place([customer], rels={"DD-CUSTOMER": "- maps_to: BO-ORDER\n"})
        result = self.query()
        self.assertIsNone(result["primary_domain"])
        self.assertEqual("UNVERIFIED", result["status"])
        self.verify("system", "唯一主要 DD")
        self.fx.place([customer, ("DD", "DD-ORDER", "data", "system", None)])
        self.assertEqual("UNVERIFIED", self.query()["status"])
        self.entity("ENT-ORDER", "", self.groups)
        self.verify("system", "data_domain_ref")

    def test_optional_store(self):
        self.fx.place([("ENT", "ENT-VIEW", "data", "system", "DD-ORDER")],
                      extras={"ENT-VIEW": dict(business_object_ref="BO-ORDER",
                                               data_domain_ref="DD-ORDER", projection_kind="query")})
        self.assertEqual([], self.query()["entities"]["ENT-VIEW"]["stores"])
        self.verify("system")
