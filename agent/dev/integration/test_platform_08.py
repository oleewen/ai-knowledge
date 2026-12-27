"""工单 08 · 模板与独立技术服务样例的公开查询。"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_four_layer_federation import FourLayerFixture, ROOT, UNIFIED_CLI, _bash5
from modules.knowledge.federation.platform_supply import query_supply
from modules.knowledge.ontology.query.business_solution import migration_preview

SUPPLIER = HERE / "fixtures/technology-service/docs"
PL = "PL-PLATFORM-EXAMPLE"


class PlatformTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fx = FourLayerFixture(tmp.name, samples=())
        self.enterprise = self.fx.roots["enterprise"] / "docs"
        self.trade = self.fx.roots["business"] / "docs"
        self.tech = self.fx.base / "technology-service/docs"
        self.tech.mkdir(parents=True)
        (self.tech.parent / ".docsconfig").write_text(
            (self.trade.parent / ".docsconfig").read_text().replace("REPO_DIR=business", "REPO_DIR=technology-service"))
        shutil.copytree(self.trade / "ontology", self.tech / "ontology")
        for docs in (self.trade, self.tech):
            (docs / "knowledge-links.yaml").write_text(
                "links:\n  - type: parent\n    name: enterprise\n"
                "    repository: https://github.com/test/enterprise.git\n"
                "    path: ${WORK_SPACE}/enterprise\n    dir: docs\n")
        # 仅装配实体，元库导航在原目录核对。
        for folder in ("business/BS", "technical/TC"):
            shutil.copytree(ROOT / "enterprise/knowledge" / folder, self.enterprise / "knowledge" / folder,
                            ignore=shutil.ignore_patterns("README.md", "chapters"))
        shutil.copytree(ROOT / "business/knowledge/product/PL", self.trade / "knowledge/product/PL")

    def test_trade_only_consumes(self):
        self.assertFalse(list(self.trade.rglob(PL + ".md")))
        shutil.copytree(SUPPLIER / "knowledge", self.tech / "knowledge")
        roots = [self.enterprise, self.trade, self.tech]
        self.assertEqual(["PL-EXAMPLE"], query_supply(roots, "BS-EXAMPLE")["products"])
        self.assertEqual([PL], query_supply(roots, "BS-TECH")["products"])
        self.assertEqual([PL, "TC-MESSAGE"], query_supply(roots, "PL-EXAMPLE")["consumes"])
        message = query_supply(roots, "TC-MESSAGE")
        self.assertEqual([PL], message["providers"])
        self.assertEqual(["PL-EXAMPLE"], message["consumers"])
        self.assertEqual({"platform_admission", "platform_recommendation",
                          "platform_retirement", "platform_exceptions"}, set(message["policy"]))
        platform = query_supply(roots, PL)
        self.assertEqual("BS-TECH", platform["owner"])
        self.assertEqual(["PL-EXAMPLE"], platform["consumers"])
        self.assertEqual([], platform["unresolved"])
        self.assertEqual(["publish", "subscribe"], platform["service"]["service_catalog"])
        for key in ("service_level", "service_access", "service_constraints", "compatibility", "exit_conditions"):
            self.assertTrue(platform["service"][key])
        self.assertEqual([], platform["adopters"])
        shutil.copytree(ROOT / "enterprise/knowledge/business", self.enterprise / "knowledge/business",
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns("README.md", "chapters", "BS"))
        for docs in roots:
            result = self.fx.run([_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(docs.parent)])
            self.assertIn(result.returncode, (0, 2), result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(0, report["summary"]["FAIL"])
            unknown = {row["rule"] for row in report["checks"] if row["status"] == "UNVERIFIED"}
            self.assertFalse(unknown - {"identity.federation_unique", "relations.federation_coverage"}, unknown)

    def test_supply_migration_inbound_references(self):
        shutil.copytree(SUPPLIER / "knowledge", self.tech / "knowledge")
        # 仅预览本票的 BS、TC 和 PL，其他领域另行核对。
        result = self.fx.run([sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                              str(self.enterprise.parent), str(self.trade.parent), str(self.tech.parent),
                              str(self.fx.roots["system"]), str(self.fx.roots["application"])])
        self.assertEqual(0, result.returncode, result.stderr or result.stdout[:800])
        report = json.loads(result.stdout)
        self.assertFalse(report["writes"])
        inbound = {row["id"]: {(ref["consumer"], ref["relation"]) for ref in row["inbound"]}
                   for row in report["sources"]}
        self.assertIn((PL, "parent"), inbound["BS-TECH"])
        self.assertNotIn((PL, "parent"), inbound["BS-EXAMPLE"])
        self.assertEqual({("PL-EXAMPLE", "consumer_refs")}, inbound[PL])
        self.assertIn((PL, "capability_refs"), inbound["TC-MESSAGE"])

    def test_legacy_supply_preview_requires_line_review(self):
        preview = migration_preview([{"id": "TPL-OLD"}, {"id": "TS-OLD"}])
        self.assertFalse(preview["writes"])
        for group in ("mappings", "blockers"):
            self.assertEqual(2, len(preview[group]))
            for row in preview[group]:
                self.assertIn("PL", row["reason"])
                self.assertNotIn("PD", row["reason"])

    def test_capability_before_supply_and_procurement_only(self):
        roots = [self.enterprise, self.trade]
        self.assertEqual([], query_supply(roots, "TC-MESSAGE")["providers"])
        self.assertEqual([PL], query_supply(roots, "PL-EXAMPLE")["unresolved"])
        self.assertEqual([], query_supply(roots, "TC-EXAMPLE")["providers"])
        self.assertIn("主库", (self.enterprise / "knowledge/technical/TC/TC-EXAMPLE.md").read_text())
        self.fx.place([("PL", "PL-VENDOR", "product", "business", None)],
                      rels={"PL-VENDOR": "- parent: BS-TECH\n"},
                      extras={"PL-VENDOR": dict(supply_mode="procured", provider="Vendor",
                                                capability_refs=["TC-MESSAGE"], service_catalog=["subscribe"])})
        vendor = self.fx.paths["PL-VENDOR"]
        target = self.tech / vendor.relative_to(self.trade)
        target.parent.mkdir(parents=True)
        vendor.rename(target)
        roots.append(self.tech)
        self.assertEqual(["PL-VENDOR"], query_supply(roots, "TC-MESSAGE")["providers"])
        supply = query_supply(roots, "PL-VENDOR")["supply"]
        self.assertEqual("UNVERIFIED", supply["usage_status"])
        self.assertFalse(supply["supplier_internal_structure_inferred"])
        self.fx.place([("APP", "APP-ORDER", "application", "system", "SYS-ORDER"),
                       ("MW", "MW-NOTICE", "technical", "application", None),
                       ("CMP", "CMP-NOTICE", "technical", "application", "MW-NOTICE")],
                      rels={"MW-NOTICE": "- implements_to: APP-ORDER\n- implements_to: TC-MESSAGE\n",
                            "CMP-NOTICE": "- implements_to: APP-ORDER\n- implements_to: MW-NOTICE\n"},
                      extras={"MW-NOTICE": dict(platform_service_refs=["PL-VENDOR#subscribe"])})
        roots.extend(self.fx.roots[layer] / "docs" for layer in ("system", "application"))
        self.assertEqual(["PL-VENDOR#subscribe"], query_supply(roots, "MW-NOTICE")["services"])
        self.assertEqual(["MW-NOTICE"], query_supply(roots, "CMP-NOTICE")["middleware"])
        for key in ("MW-NOTICE", "CMP-NOTICE"):
            self.assertEqual("UNVERIFIED", query_supply(roots, key)["runtime"])
        self.assertEqual([], query_supply(roots, "TC-EXAMPLE")["adopters"])

    def test_technical_chapters_and_capability_tree(self):
        view = ROOT / "enterprise/knowledge/technical"
        design = (ROOT / "enterprise/DESIGN.md").read_text()
        chapters = re.findall(r"^\| 技术 \| ([^|]+) \| `([a-z-]+\.md)` \|$", design, re.M)
        self.assertEqual(8, len(chapters))
        readme = (view / "README.md").read_text()
        self.assertEqual(chapters, re.findall(r"^\| (.*?) \| .*?\]\(chapters/([^)]+)\)", readme, re.M))
        overview = (view.parent / "overview/NAME-overview.md").read_text()
        expected = []
        for title, name in chapters:
            chapter = (view / "chapters" / name).read_text()
            self.assertIn("# " + title + "\n", chapter)
            self.assertIn("(../README.md)", chapter)
            for heading in re.findall(r"^## (.+)$", chapter, re.M):
                expected.append((name, heading, heading.lower().replace("/", "").replace(" ", "-")))
        self.assertEqual(expected, re.findall(
            r"\]\(\.\./technical/chapters/([^)]+)\) \| \[([^]]+)\]\(\.\./technical/chapters/\1#([^)]+)\)", overview))
        for key in ("TC-MESSAGE", "TC-SUBSCRIBE", "TC-EXAMPLE"):
            self.assertIn(f"(TC/{key}.md)", readme)
            self.assertIn(f"(knowledge/technical/TC/{key}.md)", (view.parents[1] / "INDEX-GUIDE.md").read_text())
        self.assertIn("parent: [TC-MESSAGE]", (view / "TC/TC-SUBSCRIBE.md").read_text())
        self.assertIn("children: [TC-SUBSCRIBE]", (view / "TC/TC-MESSAGE.md").read_text())
        for layer in ("business", "system"):
            for path in (ROOT / layer / "knowledge/technical/chapters").glob("*.md"):
                self.assertNotIn("企业层 technical · technical-", path.read_text(), path)
