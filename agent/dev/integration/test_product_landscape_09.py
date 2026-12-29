"""工单 09，使用公开校验报告和隔离业务库。"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import bash5
from test_four_layer_federation import FourLayerFixture, ROOT, SAMPLES, UNIFIED_CLI


class ProductLandscapeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fx = FourLayerFixture(tmp.name, samples=[])
        self.enterprise = self.fx.roots["enterprise"] / "docs"
        self.business = self.fx.roots["business"] / "docs"
        for root, kind, name in [(self.enterprise, "child", "business"),
                                 (self.business, "parent", "enterprise")]:
            (root / "knowledge-links.yaml").write_text(
                f"links:\n  - type: {kind}\n    name: {name}\n"
                f"    repository: https://github.com/test/{name}.git\n"
                f"    path: ${{WORK_SPACE}}/{name}\n    dir: docs\n")
        self.rules = self.enterprise / "knowledge/product/chapters/product-classification.md"
        self.rules.parent.mkdir(parents=True)
        self.rules.write_text("""---
product_dimensions:
  market: [single, "*", retail, wholesale]
  channel: [multi, BS-LOGISTICS, web, shop]
  other: [single, BS-OTHER, local]
---
# 产品分类
""")
        allocation = dict(ec="EC-SETTLE", role="协同", organization="清算组", scope="国内",
                          service_users="买家", requirement="当日到账")
        self.fx.place([r for r in SAMPLES if r[0] in ("BS", "BD", "EC")] +
                      [("BS", "BS-OTHER", "business", "enterprise", None)],
                      extras={"BS-LOGISTICS": dict(responsibility_org="物流中心",
                                                   ec_assignments=json.dumps([allocation]))},
                      rels={"EC-SETTLE": "- maps_to: BD-ORDER\n",
                            "BD-ORDER": "- mapped_by: EC-SETTLE\n"})

    def line(self, refs, parent="BS-LOGISTICS", **extra):
        self.fx.place([r for r in SAMPLES if r[0] == "PL"],
                      rels={"PL-ORDER": f"- parent: {parent}\n"},
                      extras={"PL-ORDER": dict(product_classes=refs, **extra)})

    def report(self, layer="enterprise", code=2):
        run = self.fx.run([bash5(), str(UNIFIED_CLI), "--repo", str(self.fx.roots[layer]),
                           "--layer", layer, "--json"])
        data = json.loads(run.stdout)
        self.assertEqual(run.returncode, code, [c for c in data["checks"] if c["status"] == "FAIL"])
        return data

    def test_dimensions_preserve_single_owner_and_derive_domain(self):
        self.line(["market=retail", "channel=web", "channel=shop"])
        for layer in ("enterprise", "business"):
            view = self.report(layer)["context"]["product_landscape"]
            self.assertEqual(view["by_bs"], {"BS-LOGISTICS": ["PL-ORDER"]})
            self.assertEqual(view["by_dimension"], {
                "market": {"retail": ["PL-ORDER"]},
                "channel": {"web": ["PL-ORDER"], "shop": ["PL-ORDER"]},
                "domain": {"BD-ORDER": ["PL-ORDER"]}})

    def test_invalid_selections_locate_line_and_dimension(self):
        for refs, dimension in [
            (["market=retail", "market=wholesale", "channel=shop"], "market"),
            (["market=retail"], "channel"),
            (["market=retail", "channel=unknown"], "channel"),
            (["market=retail", "channel=shop", "other=local"], "other"),
            (["market=retail", "channel=shop", "domain=BD-ORDER"], "domain"),
            (["market=retail", "channel=shop", "bad=value"], "bad"),
        ]:
            with self.subTest(refs=refs):
                self.line(refs)
                data = self.report(code=1)
                self.assertTrue(any(c["status"] == "FAIL" and c["object"].endswith("PL-ORDER.md")
                                    and dimension in c["evidence"] for c in data["checks"]))
                self.assertEqual(data["context"]["product_landscape"]["by_bs"], {})

    def test_planned_line_reused_across_solutions_and_partial_coverage(self):
        self.line(["market=retail", "channel=shop"], planning_status="planned",
                  plan_ref="roadmap.md#order")
        (self.business / "roadmap.md").write_text("# Order\n")
        peer = self.fx.base / "peer"
        peer.mkdir()
        (peer / ".docsconfig").write_text(
            (self.business.parent / ".docsconfig").read_text().replace("REPO_DIR=business", "REPO_DIR=peer"))
        self.fx.roots["business"] = peer
        self.fx.place([("BP", "BP-REUSE", "business", "business", None)],
                      rels={"BP-REUSE": "- parent: BS-OTHER\n"},
                      extras={"BP-REUSE": {"steps": json.dumps([
                          {"id": "S1", "kind": "execute", "name": "复用", "act": "ACT-STEP",
                           "actor": "buyer", "mode": "auto", "condition": "下单", "completion": "已提交",
                           "candidate_pl": ["PL-ORDER"], "selected_pl": ["PL-ORDER"], "next": ["END"]},
                          {"id": "END", "kind": "terminate", "outcome": "完成"}])}})
        (peer / "docs/knowledge-links.yaml").write_text(
            (self.business / "knowledge-links.yaml").read_text())
        links = self.enterprise / "knowledge-links.yaml"
        links.write_text(links.read_text() + """  - type: child
    name: peer
    repository: https://github.com/test/peer.git
    path: ${WORK_SPACE}/peer
    dir: docs
  - type: child
    name: missing
    repository: https://github.com/test/missing.git
    path: ${WORK_SPACE}/missing
    dir: docs
""")
        context = self.report()["context"]
        self.assertIn(str(self.fx.paths["BP-REUSE"]), context["source_hashes"])
        view = context["product_landscape"]
        self.assertEqual(view["by_bs"], {"BS-LOGISTICS": ["PL-ORDER"]})
        self.assertEqual(view["planned"], {"PL-ORDER": "roadmap.md#order"})
        self.assertEqual(view["uncovered"], [str(self.fx.base / "missing/docs")])
        self.assertNotIn("PD", json.dumps(view))

    def test_unverified_plan_not_counted(self):
        (self.business / "roadmap.md").write_text("# Order\n")
        for fields in ({}, {"plan_ref": "roadmap.md#missing"}, {"plan_ref": "../other.md"}):
            self.line(["market=retail", "channel=shop"], planning_status="planned", **fields)
            data = self.report()
            self.assertEqual(data["context"]["product_landscape"]["by_bs"], {})
            self.assertTrue(any(c["rule"] == "product.plan" and c["status"] == "UNVERIFIED"
                                for c in data["checks"]))

    def test_invalid_dimension_contract_and_malformed_line_fail_at_source(self):
        original = self.rules.read_text()
        for rule in ("[many, BS-OTHER, local]", "[single, BS-MISSING, local]", "[single]"):
            self.rules.write_text(original.replace("[single, BS-OTHER, local]", rule))
            data = self.report(code=1)
            self.assertTrue(any(c["object"] == str(self.rules) and c["rule"] == "product.dimensions"
                                for c in data["checks"]))
        self.rules.write_text(original)
        self.line([123])
        for layer in ("enterprise", "business"):
            data = self.report(layer, code=1)
            self.assertTrue(any("PL-ORDER.md" in c["object"] and c["status"] == "FAIL"
                                for c in data["checks"]))

    def test_owner_must_be_unique_even_for_child_records(self):
        self.line(["market=retail", "channel=web"], parent="BS-LOGISTICS\n- parent: BS-OTHER")
        data = self.report(code=1)
        self.assertEqual(data["context"]["product_landscape"]["by_bs"], {})
        self.assertTrue(any(c["rule"] == "product.owner" for c in data["checks"]))

    def test_product_chapters_follow_design_and_archive_each_heading(self):
        base = ROOT / "enterprise/knowledge"
        product = base / "product"
        design = (ROOT / "enterprise/DESIGN.md").read_text()
        expected = re.findall(r"^\| 产品 \| (.+?) \| `(product-.*?\.md)` \|$", design, re.M)
        self.assertEqual(len(expected), 5)
        readme = (product / "README.md").read_text()
        self.assertEqual(re.findall(r"^\| (.*?) \| .*?\]\(chapters/(.*?)\)", readme, re.M), expected)
        overview = (base / "overview/NAME-overview.md").read_text()
        rows = [line for line in overview.splitlines() if "../product/chapters/" in line]
        headings = []
        for title, filename in expected:
            chapter = (product / "chapters" / filename).read_text()
            self.assertIn(f"# {title}\n", chapter)
            self.assertIn("](../README.md)", chapter)
            for h in re.findall(r"^## (.+)$", chapter, re.M):
                anchor = h.lower().replace("/", "").replace(" ", "-")
                link = f"../product/chapters/{filename}"
                headings.append(f"| [{title}]({link}) | [{h}]({link}#{anchor}) |")
        self.assertEqual([line.rsplit(" ", 2)[0] for line in rows], headings)
        for old, new in [("overview", "strategy"), ("ux", "experience")]:
            self.assertFalse((product / "chapters" / f"product-{old}.md").exists())
            for layer in ("business", "system"):
                folder = ROOT / layer / "knowledge/product"
                page = (folder / "chapters" / f"product-{old}.md").read_text()
                self.assertIn(f"企业层 product · product-{new}", page)
                for path in folder.rglob("*.md"):
                    self.assertNotIn(f"企业层 product · product-{old}", path.read_text(), path)

    def test_duplicate_definition_is_not_counted_twice(self):
        self.line(["market=retail", "channel=web"])
        source = self.fx.paths["PL-ORDER"]
        (source.parent / "copy").mkdir()
        (source.parent / "copy" / source.name).write_text(source.read_text())
        data = self.report(code=1)
        self.assertEqual(data["context"]["product_landscape"]["by_bs"], {})

    def test_supported_capability_domains_are_distinct_from_owner_domain(self):
        self.line(["market=retail", "channel=web"], capability_refs=["DC-ETA"])
        self.fx.place([r for r in SAMPLES if r[0] in ("DC", "BSD", "BD")],
                      rels={"DC-ETA": "- maps_to: BSD-ORDER-L1\n",
                            "BD-ORDER": "- children: BSD-ORDER-L1\n- mapped_by: EC-SETTLE\n",
                            "BSD-ORDER-L1": "- parent: BD-ORDER\n"})
        data = self.report()
        groups = data["context"]["product_landscape"]["by_dimension"]
        self.assertEqual(groups["dc_domain"], {"BSD-ORDER-L1": ["PL-ORDER"]})
        self.assertEqual(groups["domain"], {"BD-ORDER": ["PL-ORDER"]})

    def test_unrelated_scope_does_not_check_product_references(self):
        self.line(["bad=value"])
        run = self.fx.run([bash5(), str(UNIFIED_CLI), "--repo", str(self.fx.roots["enterprise"]),
                           "--layer", "enterprise", "--scope", "knowledge/business", "--json"])
        self.assertNotIn("product_landscape", json.loads(run.stdout)["context"])
        self.assertEqual(run.returncode, 2)
