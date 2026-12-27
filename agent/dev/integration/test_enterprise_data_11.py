"""企业数据标准的导航与跨板块追溯。"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_four_layer_federation import FourLayerFixture, ROOT
from modules.knowledge.federation.data_ownership import query_lineage

DATA = ROOT / "enterprise/knowledge/data"


class EnterpriseDataTests(unittest.TestCase):
    def test_chapter_and_archive_order(self):
        design = (ROOT / "enterprise/DESIGN.md").read_text()
        expected = re.findall(r"^\| 数据 \| (.+?) \| `(data-[\w-]+\.md)` \|$", design, re.M)
        self.assertEqual(7, len(expected))
        guide = (DATA / "README.md").read_text()
        self.assertEqual(expected, re.findall(
            r"^\| ([^|]+) \| \[.*?\]\(chapters/([\w.-]+)\)", guide, re.M))
        archive = (DATA.parent / "overview/NAME-overview.md").read_text()
        rows = []
        for title, filename in expected:
            chapter = (DATA / "chapters" / filename).read_text()
            self.assertEqual([title], re.findall(r"^# (.+)$", chapter, re.M))
            sections = re.findall(r"^## (.+)$", chapter, re.M)
            self.assertTrue(sections, title)
            link = f"../data/chapters/{filename}"
            rows.extend(f"| [{title}]({link}) | [{section}]({link}#{section}) |"
                        for section in sections)
        self.assertEqual(rows, [line.rsplit("|", 2)[0] + "|" for line in archive.splitlines()
                                if "../data/chapters/" in line])

    def test_legacy_routes_and_downstream_guidance(self):
        legacy = (DATA / "chapters/data-overview.md").read_text()
        for section, destination in (("设计原则", "principles"), ("架构全景", "landscape"),
                                     ("生命周期", "principles")):
            body = legacy.split(f"## {section}\n", 1)[1].split("\n## ", 1)[0]
            self.assertIn(f"(data-{destination}.md#{section})", body)
        for layer in ("business", "system"):
            for path in (ROOT / layer / "knowledge/data").rglob("*.md"):
                self.assertNotRegex(path.read_text(), r"企业[^。；\n]*data · data-overview", path)

    def test_standard_scope_against_lineage(self):
        standards = (DATA / "chapters/data-standards.md").read_text()
        rows = [tuple(map(str.strip, line.strip("|").split("|")))
                for line in standards.splitlines() if line.startswith("| BO-")]
        cases = [
            ("BO-ORDER", "DD-ORDER", "交易订单", "交易", "确认时间", "订单确认记录", "订单应用", "履约"),
            ("BO-FULFILLMENT", "DD-FULFILLMENT", "履约单", "履约", "出库时间", "出库凭据", "履约应用", "物流"),
            ("BO-PARCEL", "DD-PARCEL", "包裹", "物流", "签收时间", "签收凭据", "物流应用", "交易、履约"),
        ]
        self.assertEqual(cases, rows)
        for item, bs in zip(rows, ("BS-TRADE", "BS-FULFILLMENT", "BS-LOGISTICS")):
            bo, dd, _, _, field, source, writer, consumer = item
            with self.subTest(bo=bo), tempfile.TemporaryDirectory() as tmp:
                fx = FourLayerFixture(tmp, samples=())
                business = fx.roots["business"] / "docs"
                system = fx.roots["system"] / "docs"
                for docs, parent in ((business, "enterprise"), (system, "business")):
                    (docs / "knowledge-links.yaml").write_text(
                        f"links:\n  - type: parent\n    name: {parent}\n"
                        f"    repository: https://example.org/{parent}.git\n"
                        f"    path: ${{WORK_SPACE}}/{parent}\n    dir: docs\n")
                ent = bo.replace("BO-", "ENT-")
                groups = {field: dict(authoritative_source=source, writers=[writer],
                                      consumers=consumer.split("、"))}
                fx.place([("BS", bs, "business", "enterprise", None),
                          ("BO", bo, "business", "business", None),
                          ("ENT", ent, "data", "system", dd)],
                         extras={bo: dict(main_definition_bs=bs),
                                 ent: dict(business_object_ref=bo, data_domain_ref=dd,
                                           attribute_group=json.dumps(groups))})
                missing = query_lineage(business, bo, consumers=[system])
                self.assertEqual("UNVERIFIED", missing["status"])
                self.assertEqual([ent], missing["unknown_domains"][dd])
                self.assertIsNone(missing["entities"][ent]["main_library"])
                fx.place([("DD", dd, "data", "system", None)],
                         rels={dd: f"- maps_to: {bo}\n"})
                result = query_lineage(business, bo, consumers=[system])
                self.assertEqual("PASS", result["status"], result)
                self.assertEqual(dd, result["primary_domain"])
                self.assertEqual(groups, result["entities"][ent]["groups"])
