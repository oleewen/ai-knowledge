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
        self.place("PL-PLATFORM", owner="BS-SHARED", supply_mode="self_built",
                   capability_refs=["DC-ETA", "TC-MQ"])
        self.place("PL-SMS", owner="BS-SHARED", supply_mode="procured", provider="Vendor")
        self.place("PL-ORDER", owner="BS-LOGISTICS", supply_mode="self_built",
                   consumer_refs=["PL-PLATFORM", "TC-MQ"])

    def place(self, key, owner=None, links=(), **fields):
        kind = key.split("-")[0]
        _, _, view, layer, parent = next(r for r in federation.SAMPLES if r[0] == kind)
        body = f"- parent: {owner}\n" if owner else ""
        body += "".join(f"- implements_to: {ref}\n" for ref in links)
        self.fx.place([(kind, key, view, layer, parent)], rels={key: body}, extras={key: fields})

    def query(self, target):
        from modules.knowledge.federation.platform_supply import query_supply
        return query_supply(self.roots, target)

    def test_portfolio(self):
        self.assertEqual({"PL-PLATFORM", "PL-SMS"}, set(self.query("BS-SHARED")["products"]))
        platform = self.query("PL-PLATFORM")
        self.assertEqual("BS-SHARED", platform["owner"])
        self.assertEqual(["DC-ETA"], platform["supports"])
        self.assertEqual(["TC-MQ"], platform["provides"])
        self.assertEqual(["PL-ORDER"], platform["consumers"])
        self.assertEqual(["PL-PLATFORM"], self.query("TC-MQ")["providers"])
        self.assertEqual(["PL-ORDER"], self.query("TC-MQ")["consumers"])
        self.assertEqual(["PL-PLATFORM", "TC-MQ"], self.query("PL-ORDER")["consumes"])

    def catalog(self):
        self.place("PL-PLATFORM", owner="BS-SHARED", supply_mode="self_built",
                   capability_refs=["DC-ETA", "TC-MQ"], service_catalog=["publish", "subscribe"],
                   service_access="申请令牌", service_constraints="内网", compatibility="v2",
                   service_level="99.95%", exit_conditions="迁出后撤销令牌")
        self.place("MW-KAFKA", links=["APP-FF"], product_refs=["PL-PLATFORM"],
                   platform_service_refs=["PL-PLATFORM#publish"])
        self.place("CMP-CONSUMER", links=["APP-FF"], capability_refs=["TC-MQ"])

    def test_adoption(self):
        self.catalog()
        self.assertEqual(["PL-PLATFORM"], self.query("MW-KAFKA")["adopts"])
        self.assertEqual(["TC-MQ"], self.query("CMP-CONSUMER")["adopts"])
        self.assertEqual(["CMP-CONSUMER"], self.query("TC-MQ")["adopters"])
        platform = self.query("PL-PLATFORM")
        self.assertEqual(["MW-KAFKA"], platform["adopters"])
        self.assertEqual(dict(service_catalog=["publish", "subscribe"], service_access="申请令牌",
                              service_constraints="内网", compatibility="v2", service_level="99.95%",
                              exit_conditions="迁出后撤销令牌"), platform["service"])

    def sms(self, *proofs):
        evidence = [dict(kind="purchase_contract", ref="合同1"), *proofs]
        self.place("PL-SMS", owner="BS-SHARED", supply_mode="procured",
                   provider="Vendor", evidence_refs=json.dumps(evidence))
        return self.query("PL-SMS")["supply"]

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
            ("PL-SMS", "service_catalog", ["sms", "sms"]),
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
        keys = ("PL-PLATFORM", "PL-ORDER", "PL-SMS", "MW-KAFKA", "CMP-CONSUMER")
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
        self.place("MW-KAFKA", product_refs=["PL-UNKNOWN"])
        result = self.query("MW-KAFKA")
        self.assertEqual([], result["adopts"])
        self.assertEqual(["PL-UNKNOWN"], result["unresolved"])

    def test_cross_library(self):
        other = self.fx.base / "shared"
        other.mkdir()
        root = self.fx.roots["business"]
        config = (root / ".docsconfig").read_text()
        (other / ".docsconfig").write_text(config.replace("REPO_DIR=business", "REPO_DIR=shared"))
        for key in ("PL-PLATFORM", "PL-SMS"):
            source = self.fx.paths[key]
            dest = other / source.relative_to(root)
            dest.parent.mkdir(parents=True)
            source.rename(dest)
        self.roots.append(other / "docs")
        self.assertEqual(["PL-PLATFORM", "TC-MQ"], self.query("PL-ORDER")["consumes"])
        self.assertEqual(["PL-ORDER"], self.query("PL-PLATFORM")["consumers"])
        self.roots.pop()
        self.assertEqual(["PL-PLATFORM"], self.query("PL-ORDER")["unresolved"])

    def test_platform_governance(self):
        from modules.knowledge.ontology.model import frontmatter
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.place("PL-PLATFORM", owner="BS-SHARED", supply_mode="mixed",
                   platform_restrictions="限国内",
                   platform_lifecycle="运营", service_catalog=["publish"])
        path = self.fx.paths["PL-PLATFORM"]
        text = path.read_text()
        match = frontmatter.FRONTMATTER_RE.match(text)
        profile = parse_ontology_profile(frontmatter.parse(match[1]))
        path.write_text(render_ontology_profile(profile) + text[match.end():])
        service = self.query("PL-PLATFORM")["service"]
        self.assertEqual("限国内", service["platform_restrictions"])
        self.assertEqual("运营", service["platform_lifecycle"])

    def test_runtime_links(self):
        self.catalog()
        self.place("MW-LOG", links=["APP-FF"])
        self.place("CMP-CONSUMER", links=["APP-FF", "MW-LOG", "MW-KAFKA"],
                   platform_service_refs=["PL-PLATFORM#publish", "PL-PLATFORM#gone"])
        result = self.query("CMP-CONSUMER")
        self.assertEqual("APP-FF", result["app"])
        self.assertEqual(["MW-KAFKA", "MW-LOG"], result["middleware"])
        self.assertEqual(["PL-PLATFORM#publish"], result["services"])
        self.assertEqual(["PL-PLATFORM#gone"], result["unresolved"])
        self.assertEqual("UNVERIFIED", result["runtime"])
        self.place("CMP-CONSUMER", links=["APP-FF", "TC-MQ"])
        self.assertEqual([], self.query("CMP-CONSUMER")["middleware"])

    def test_migrate_platform(self):
        from modules.knowledge.federation.platform_supply import migrate_platform
        old = dict(id="PD-MQ", hierarchy="PD", main_definition_bs="BS-SHARED",
                   supply_mode="mixed", service_catalog=["publish"], provider="Vendor")
        migrated = migrate_platform(old, "PL-MQ")
        self.assertEqual("BS-SHARED", migrated["parent"])
        self.assertEqual(["PL-MQ#publish"], migrated["services"])
        self.assertEqual("mixed", migrated["fields"]["supply_mode"])
        self.assertEqual("PD-MQ", old["id"])
        with self.assertRaises(ValueError):
            migrate_platform(dict(old, service_catalog=[]), "PL-MQ")

    def test_direct_runtime(self):
        evidence = dict(runtime_version="1", configuration_source="config", deployment="prod",
                        quality_requirements="NFR-01", monitoring="metric", alerting="alert",
                        diagnosis="runbook", rollback="previous", recovery="restore",
                        credential_ref="ref:vault/mq", evidence_status="VERIFIED")
        self.place("CMP-CONSUMER", links=["APP-FF", "TC-MQ"], **evidence)
        result = self.query("CMP-CONSUMER")
        self.assertEqual(["TC-MQ"], result["adopts"])
        self.assertEqual("PASS", result["runtime"])
        self.assertEqual([], result["middleware"])
        evidence.pop("quality_requirements")
        self.place("CMP-CONSUMER", links=["APP-FF"], **evidence)
        self.assertEqual("UNVERIFIED", self.query("CMP-CONSUMER")["runtime"])
        self.place("CMP-CONSUMER", credential_ref="ref:")
        with self.assertRaises(ValueError):
            self.query("CMP-CONSUMER")

    def test_enterprise_policy(self):
        self.place("TC-MQ", platform_admission="审查", platform_exceptions=["限国内"])
        policy = self.query("TC-MQ")["policy"]
        self.assertEqual("审查", policy["platform_admission"])
        self.assertEqual(["限国内"], policy["platform_exceptions"])
        self.place("PL-PLATFORM", owner="BS-SHARED", platform_admission="自行准入")
        with self.assertRaisesRegex(ValueError, "企业"):
            self.query("PL-PLATFORM")

    def test_service_only_adoption(self):
        self.catalog()
        self.place("CMP-CONSUMER", links=["APP-FF"],
                   platform_service_refs=["PL-PLATFORM#subscribe"])
        self.assertEqual(["PL-PLATFORM"], self.query("CMP-CONSUMER")["adopts"])
        self.assertEqual(["CMP-CONSUMER", "MW-KAFKA"], self.query("PL-PLATFORM")["adopters"])
        self.place("CMP-CONSUMER", links=["APP-FF"],
                   platform_service_refs=["PL-PLATFORM#gone"])
        self.assertEqual([], self.query("CMP-CONSUMER")["adopts"])

    def test_multiple_middleware_and_single_app(self):
        from test_four_layer_federation import UNIFIED_CLI, _bash5
        for key in ("MW-KAFKA", "MW-LOG"):
            self.place(key, links=["APP-FF"])
            path = self.fx.paths[key]
            path.write_text(path.read_text().replace("## 关系", "## 关系\n\n- implemented_by: CMP-CONSUMER"))
        for apps in (["APP-FF"], ["APP-FF", "APP-SECOND"]):
            self.place("CMP-CONSUMER", links=apps + ["MW-KAFKA", "MW-LOG"])
            result = self.fx.run([_bash5(), str(UNIFIED_CLI), "--json", "--repo",
                                  str(self.fx.roots["application"])])
            if len(apps) == 1:
                self.assertIn(result.returncode, (0, 2), result.stdout[-500:])
            else:
                self.assertEqual(1, result.returncode)
                self.assertIn("只能归属一个 APP", result.stdout)
