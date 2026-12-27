"""B17 企业应用原则与订单样例。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENTERPRISE = ROOT / "enterprise"
VIEW = ENTERPRISE / "knowledge/application"
SYSTEM = ROOT / "system/knowledge/application"


class ApplicationPrinciplesTests(unittest.TestCase):
    def test_reading_order_and_archive_targets(self):
        design = (ENTERPRISE / "DESIGN.md").read_text()
        chapters = re.findall(r"^\| 应用 \| ([^|]+) \| `([\w-]+\.md)`", design, re.M)
        self.assertEqual(5, len(chapters))
        guide = (VIEW / "README.md").read_text()
        self.assertEqual(chapters, re.findall(r"^\| ([^|]+) \| .*?\]\(chapters/([^)]+)\)", guide, re.M))
        rows = []
        for title, name in chapters:
            chapter = (VIEW / "chapters" / name).read_text()
            self.assertIn(f"\n# {title}\n", chapter)
            self.assertIn("](../README.md)", chapter)
            headings = re.findall(r"^## (.+)$", chapter, re.M)
            self.assertTrue(headings)
            target = f"../application/chapters/{name}"
            rows.extend(f"| [{title}]({target}) | [{h}]({target}#{h}) |" for h in headings)
        overview = (VIEW.parent / "overview/NAME-overview.md").read_text()
        self.assertEqual(rows, [line.rsplit("|", 2)[0] + "|" for line in overview.splitlines()
                                if "../application/chapters/" in line])

    def test_order_scope_and_exception(self):
        chapters = VIEW / "chapters"
        principle = (chapters / "architecture-principles.md").read_text()
        scope = (chapters / "application-landscape.md").read_text()
        system = (SYSTEM / "chapters/application-architecture.md").read_text()
        for text in (principle, scope, system):
            self.assertIn("AA-01", text)
        for path in VIEW.rglob("*.md"):
            self.assertNotRegex(path.read_text(), r"ontology:|(?:SYS|APP)-EXAMPLE")
        for identity in ("SYS-EXAMPLE", "APP-EXAMPLE"):
            target = re.search(rf"\[{identity}\]\(([^)]+)\)", system)
            self.assertIsNotNone(target, identity)
            entity = (SYSTEM / "chapters" / target[1]).read_text()
            self.assertIn(f'id: "{identity}"', entity)
            if identity == "SYS-EXAMPLE":
                self.assertIn("architecture-principles", entity)
                self.assertIn("AA-01", entity)
            else:
                self.assertIn("implements_to: [SYS-EXAMPLE]", entity)
        governance = (chapters / "architecture-governance.md").read_text()
        for text in (system, governance):
            self.assertIn("GAP-ORDER-01", text)
            self.assertIn("待核实", text)
        for evidence in ("批准", "2026-12-31", "补偿", "例外适用", "复评"):
            self.assertIn(evidence, system)
