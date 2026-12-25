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
                       ("DS", "DS-SHARED", "data", "system", "DD-ORDER")])
        self.groups = {"phone": dict(authoritative_source="CRM", writers=["客服"], consumers=["配送"]),
                       "level": dict(authoritative_source="会员中心", writers=["运营"], consumers=["营销"])}
        self.entity("ENT-CUSTOMER", "DD-CUSTOMER", self.groups)
        self.entity("ENT-ORDER", "DD-ORDER", {"total": dict(
            authoritative_source="交易", writers=["结算"], consumers=["财务"])})

    def entity(self, eid, dd, groups):
        self.fx.place([("ENT", eid, "data", "system", "DD-ORDER/DS-SHARED")],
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
            self.assertEqual(["DS-SHARED"], rows[eid]["stores"])
            self.assertEqual(str(self.docs), rows[eid]["main_library"])
        self.assertEqual(self.groups, rows["ENT-CUSTOMER"]["groups"])

    def test_incomplete_group(self):
        del self.groups["phone"]["writers"]
        self.entity("ENT-CUSTOMER", "DD-CUSTOMER", self.groups)
        self.verify("system", "phone 缺少 writers")
        result = self.query()
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn("ENT-CUSTOMER", str(result["gaps"]))

    def test_projection(self):
        api = "APP-FF/MS-PARCEL/API-ETA"
        self.fx.place([r for r in inheritance.federation.SAMPLES if r[1] == api] + [
            ("VO", "VO-CONTACT", "business", "system", "BC-SHIPPING"),
            ("TBL", "TBL-PHONE", "data", "application", "ENT-CUSTOMER"),
            ("PDS", "PDS-LEVEL", "data", "application", "ENT-CUSTOMER")],
            extras={"VO-CONTACT": dict(business_object_ref="BO-ORDER"),
                    api: dict(data_evidence=["read:TBL-PHONE", "write:PDS-LEVEL"]),
                    "TBL-PHONE": dict(projection_target="ENT-CUSTOMER"),
                    "PDS-LEVEL": dict(projection_target="ENT-CUSTOMER")})
        self.verify("system")
        self.verify("application")
        result = self.query(self.docs, self.fx.roots["application"] / "docs")
        self.assertEqual("PASS", result["status"], result)
        self.assertEqual(["VO-CONTACT"], result["models"])
        projection = result["entities"]["ENT-CUSTOMER"]
        self.assertEqual("query", projection["projection"])
        self.assertEqual({"TBL-PHONE": {"read": [api], "write": []},
                          "PDS-LEVEL": {"read": [], "write": [api]}}, projection["physical"])
        self.assertFalse(result["entities"]["ENT-ORDER"]["physical"])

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
            "    target_layer: system\n    entity_ids: [DD-CUSTOMER, DS-SHARED]\n")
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
