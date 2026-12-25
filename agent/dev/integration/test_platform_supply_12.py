"""D06 / AC10 — 产品供给、实际采用和外采凭证。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model_version_01 as federation


class SupplyTests(unittest.TestCase):
    reports = federation.ModelVersionTests.reports
    rejected = federation.ModelVersionTests.rejected

    def setUp(self):
        federation.ModelVersionTests.setUp(self)
        self.roots = [root / "docs" for root in self.fx.roots.values()]
        self.place("BS-SHARED")
        self.place("PD-PLATFORM", main_definition_bs="BS-SHARED", supply_mode="self_built",
                   capability_refs=["DC-ETA", "TC-MQ"])
        self.place("PD-SMS", main_definition_bs="BS-SHARED", supply_mode="procured", provider="Vendor")
        self.place("PD-ORDER", main_definition_bs="BS-LOGISTICS", supply_mode="self_built",
                   consumer_refs=["PD-PLATFORM", "TC-MQ"])

    def place(self, key, **fields):
        kind = key.split("-")[0]
        _, _, view, layer, parent = next(r for r in federation.SAMPLES if r[0] == kind)
        self.fx.place([(kind, key, view, layer, parent)], extras={key: fields})

    def query(self, target):
        from modules.knowledge.federation.platform_supply import query_supply
        return query_supply(self.roots, target)

    def test_portfolio(self):
        self.assertEqual({"PD-PLATFORM", "PD-SMS"}, set(self.query("BS-SHARED")["products"]))
        platform = self.query("PD-PLATFORM")
        self.assertEqual("BS-SHARED", platform["owner"])
        self.assertEqual(["DC-ETA"], platform["supports"])
        self.assertEqual(["TC-MQ"], platform["provides"])
        self.assertEqual(["PD-ORDER"], platform["consumers"])
        self.assertEqual(["PD-PLATFORM"], self.query("TC-MQ")["providers"])
        self.assertEqual(["PD-ORDER"], self.query("TC-MQ")["consumers"])
        self.assertEqual(["PD-PLATFORM", "TC-MQ"], self.query("PD-ORDER")["consumes"])

    def catalog(self):
        self.place("PD-PLATFORM", main_definition_bs="BS-SHARED", supply_mode="self_built",
                   capability_refs=["DC-ETA", "TC-MQ"], service_catalog=["publish", "subscribe"],
                   service_access="申请令牌", service_constraints="内网", compatibility="v2",
                   service_level="99.95%", exit_conditions="迁出后撤销令牌")
        self.place("MW-KAFKA", product_refs=["PD-PLATFORM"])
        self.place("CMP-CONSUMER", capability_refs=["TC-MQ"])

    def test_adoption(self):
        self.catalog()
        self.assertEqual(["PD-PLATFORM"], self.query("MW-KAFKA")["adopts"])
        self.assertEqual(["TC-MQ"], self.query("CMP-CONSUMER")["adopts"])
        self.assertEqual(["CMP-CONSUMER"], self.query("TC-MQ")["adopters"])
        platform = self.query("PD-PLATFORM")
        self.assertEqual(["MW-KAFKA"], platform["adopters"])
        self.assertEqual(dict(service_catalog=["publish", "subscribe"], service_access="申请令牌",
                              service_constraints="内网", compatibility="v2", service_level="99.95%",
                              exit_conditions="迁出后撤销令牌"), platform["service"])

    def sms(self, *proofs):
        evidence = [dict(kind="purchase_contract", ref="合同1"), *proofs]
        self.place("PD-SMS", main_definition_bs="BS-SHARED", supply_mode="procured",
                   provider="Vendor", evidence_refs=json.dumps(evidence))
        return self.query("PD-SMS")["supply"]

    def test_sms(self):
        acceptance = dict(kind="acceptance", scope="国内", ref="验收1")
        domestic = dict(kind="service_record", scope="国内", ref="回执1")
        overseas = dict(kind="service_record", scope="跨境", ref="回执2")
        for proofs in ((), (acceptance,), (domestic,), (acceptance, overseas)):
            result = self.sms(*proofs)
            self.assertTrue(result["procurement_confirmed"])
            self.assertEqual("UNVERIFIED", result["usage_status"])
            self.assertFalse(result["usage_confirmed"])
        result = self.sms(acceptance, domestic, overseas)
        self.assertEqual(["国内"], result["verified_scopes"])
        self.assertEqual(["跨境"], result["unverified_scopes"])
        self.assertTrue(result["usage_confirmed"])
        self.assertFalse(result["supplier_internal_structure_inferred"])
        self.assertNotIn("SYS-", json.dumps(result))

    def test_validation(self):
        self.catalog()
        self.sms()
        for layer in ("business", "application"):
            for name, result in self.fx.three_paths(layer).items():
                self.assertIn(result.returncode, (0, 2), (name, result.stdout[-500:]))
        for key, field, invalid in (
            ("PD-SMS", "main_definition_bs", ["BS-SHARED", "BS-LOGISTICS"]),
            ("MW-KAFKA", "product_refs", ["TC-MQ"]),
        ):
            self.place(key, **{field: invalid})
            self.rejected("application" if key.startswith("MW") else "business",
                          self.fx.paths[key], (field,))

    def test_reopen(self):
        from modules.knowledge.ontology.model import frontmatter
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.catalog()
        self.sms(dict(kind="acceptance", scope="国内", ref="验收1"),
                 dict(kind="service_record", scope="国内", ref="回执1"))
        keys = ("PD-PLATFORM", "PD-ORDER", "PD-SMS", "MW-KAFKA", "CMP-CONSUMER")
        expected = {key: self.query(key) for key in keys}
        for key in keys:
            path = self.fx.paths[key]
            text = path.read_text()
            match = frontmatter.FRONTMATTER_RE.match(text)
            profile = parse_ontology_profile(frontmatter.parse(match[1]))
            path.write_text(render_ontology_profile(profile) + text[match.end():])
        for key in keys:
            self.assertEqual(expected[key], self.query(key))

    def test_missing_target(self):
        self.place("MW-KAFKA", product_refs=["PD-UNKNOWN"])
        result = self.query("MW-KAFKA")
        self.assertEqual([], result["adopts"])
        self.assertEqual(["PD-UNKNOWN"], result["unresolved"])

    def test_cross_library(self):
        other = self.fx.base / "shared"
        other.mkdir()
        root = self.fx.roots["business"]
        config = (root / ".docsconfig").read_text()
        (other / ".docsconfig").write_text(config.replace("REPO_DIR=business", "REPO_DIR=shared"))
        for key in ("PD-PLATFORM", "PD-SMS"):
            source = self.fx.paths[key]
            dest = other / source.relative_to(root)
            dest.parent.mkdir(parents=True)
            source.rename(dest)
        self.roots.append(other / "docs")
        self.assertEqual(["PD-PLATFORM", "TC-MQ"], self.query("PD-ORDER")["consumes"])
        self.assertEqual(["PD-ORDER"], self.query("PD-PLATFORM")["consumers"])
        self.roots.pop()
        self.assertEqual(["PD-PLATFORM"], self.query("PD-ORDER")["unresolved"])

    def test_platform_governance(self):
        from modules.knowledge.ontology.model import frontmatter
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.place("PD-PLATFORM", main_definition_bs="BS-SHARED", supply_mode="joint",
                   platform_restrictions="限国内", platform_retirement="迁移到新版",
                   platform_lifecycle="运营", service_catalog=["publish"])
        path = self.fx.paths["PD-PLATFORM"]
        text = path.read_text()
        match = frontmatter.FRONTMATTER_RE.match(text)
        profile = parse_ontology_profile(frontmatter.parse(match[1]))
        path.write_text(render_ontology_profile(profile) + text[match.end():])
        service = self.query("PD-PLATFORM")["service"]
        self.assertEqual("限国内", service["platform_restrictions"])
        self.assertEqual("迁移到新版", service["platform_retirement"])
        self.assertEqual("运营", service["platform_lifecycle"])
