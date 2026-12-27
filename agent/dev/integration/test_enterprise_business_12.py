"""从企业业务入口核对章节、归档与方案责任。"""
import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
BUSINESS = ROOT / "enterprise/knowledge/business"


class EnterpriseBusinessTests(unittest.TestCase):
    def test_chapter_and_archive_order(self):
        design = (ROOT / "enterprise/DESIGN.md").read_text()
        expected = re.findall(r"^\| 业务 \| (.+?) \| `([\w-]+\.md)` \|$", design, re.M)
        self.assertEqual(9, len(expected))
        guide = (BUSINESS / "README.md").read_text()
        self.assertEqual(expected, re.findall(
            r"^\| ([^|]+) \| \[.*?\]\(chapters/([\w.-]+)\)", guide, re.M))
        archive = (BUSINESS.parent / "overview/NAME-overview.md").read_text()
        rows = []
        for title, filename in expected:
            chapter = (BUSINESS / "chapters" / filename).read_text()
            self.assertEqual([title], re.findall(r"^# (.+)$", chapter, re.M))
            sections = re.findall(r"^## (.+)$", chapter, re.M)
            self.assertTrue(sections, title)
            link = f"../business/chapters/{filename}"
            rows.extend(f"| [{title}]({link}) | [{section}]({link}#{section}) |"
                        for section in sections)
        self.assertEqual(rows, [line.rsplit("|", 2)[0] + "|" for line in archive.splitlines()
                                if "../business/chapters/" in line])

    def test_archive_routes_and_downstream_references(self):
        for old, new in (("overview", "mission-and-vision"),
                         ("capability", "enterprise-capability"),
                         ("roles-and-organization", "organization-and-responsibility"),
                         ("value-chain", "value-chain-and-stream")):
            legacy = (BUSINESS / f"chapters/business-{old}.md").read_text()
            sections = re.findall(r"^## (.+)$", legacy, re.M)
            self.assertTrue(sections)
            for section in sections:
                target = "enterprise-strategy" if section in ("业务目标", "业务范围") else new
                body = legacy.split(f"## {section}\n", 1)[1].split("\n## ", 1)[0]
                self.assertIn(f"({target}.md#{section})", body)
                self.assertIn(f"\n## {section}\n", (BUSINESS / f"chapters/{target}.md").read_text())
            for layer in ("business", "system"):
                name = old + "-map" if layer == "system" and old == "capability" else old
                page = ROOT / layer / f"knowledge/business/chapters/business-{name}.md"
                self.assertIn(f"企业层 business · {new}", page.read_text())

    def test_enterprise_entry_and_entity_links(self):
        hub = (BUSINESS.parent / "README.md").read_text()
        for view in ("business", "product", "application", "data", "technical"):
            self.assertIn(f"({view}/README.md)", hub)
        self.assertIn("(technical/README.md#实体)", hub)
        self.assertIn("(business/README.md#实体)", hub)
        guide = (BUSINESS / "README.md").read_text()
        index = (BUSINESS.parents[1] / "INDEX-GUIDE.md").read_text()
        for kind in ("VC", "VS", "BD", "BSD", "EC", "BU", "BS", "BI"):
            folder = BUSINESS / ("BD" if kind == "BSD" else kind)
            paths = list(folder.rglob(f"{kind}-*.md"))
            self.assertTrue(paths, kind)
            for path in paths:
                link = path.relative_to(BUSINESS)
                self.assertIn(f"({link})", guide)
                self.assertIn(f"(knowledge/business/{link})", index)

    def test_approved_goal_to_delivery_assignments(self):
        chapters = BUSINESS / "chapters"
        mission = (chapters / "mission-and-vision.md").read_text()
        self.assertIn("(enterprise-strategy.md#业务目标)", mission)
        strategy = (chapters / "enterprise-strategy.md").read_text()
        for term in ("获批", "批准依据", "生效条件", "适用范围", "现行要求", "运行证据",
                     "(../VS/VS-PURCHASE.md)", "deliver", "(business-solution.md#订单服务分配)"):
            self.assertIn(term, strategy)
        solution = (chapters / "business-solution.md").read_text()
        rows = [line.strip("|").split("|") for line in solution.splitlines()
                if line.startswith("| [")]
        self.assertEqual(4, len(rows))
        seen = set()
        for link, org, primary, support, use in rows:
            filename = re.search(r"\(\.\./BS/(BS-[A-Z]+\.md)\)", link)[1]
            page = (BUSINESS / "BS" / filename).read_text()
            bs = yaml.safe_load(page.split("---", 2)[1])["ontology"]
            seen.add(bs["id"])
            self.assertEqual(bs["responsibility_org"], org.strip())
            assignments = json.loads(bs["ec_assignments"])
            for role, cell in zip(("主责", "协同", "使用"), (primary, support, use)):
                self.assertCountEqual([a["ec"] for a in assignments if a["role"] == role],
                                      re.findall(r"\.\./EC/(EC-[A-Z]+)\.md", cell))
        self.assertEqual({"BS-EXAMPLE", "BS-FULFILLMENT", "BS-LOGISTICS", "BS-TECH"}, seen)
