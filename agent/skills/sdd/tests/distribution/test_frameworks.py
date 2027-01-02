from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.lib import frameworks


class Frameworks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pages = self.root / "references/frameworks"
        self.pages.mkdir(parents=True)

    def declare(self, key, header=None):
        path = self.pages / f"{key}.md"
        path.write_text("---\n" + (header or f"id: {key}\nname: Sample") + "\n---\nBody")
        return path

    def test_selection(self):
        for key in ("tospec", "demo-v2", "other"):
            self.declare(key)
        select = frameworks.select_framework
        self.assertEqual(select(root=self.root), "tospec")
        self.assertEqual(select(root=self.root, project="demo-v2"), "demo-v2")
        self.assertEqual(select(root=self.root, project="other", requested="demo-v2"), "demo-v2")
        self.assertEqual(select(root=self.root, project="other", current="demo-v2"), "demo-v2")
        with self.assertRaisesRegex(ValueError, "迁移"):
            select(root=self.root, current="other", requested="demo-v2")

    def test_hardlinked_declaration_is_rejected(self):
        import os

        os.link(self.declare("demo"), self.root / "outside.md")
        with self.assertRaises(ValueError):
            frameworks.select_framework(root=self.root, requested="demo")
        names, errors = frameworks.list_frameworks(root=self.root)
        self.assertNotIn("demo", names)
        self.assertIn("demo.md", errors)

    def test_invalid_preference_never_falls_back(self):
        self.declare("tospec")
        self.declare("custom")
        self.declare("linked").rename(self.root / "outside.md")
        (self.pages / "linked.md").symlink_to(self.root / "outside.md")
        for key in ("custom", "", "unknown", "../../outside", "linked", ["tospec"]):
            with self.subTest(key=key), self.assertRaises(ValueError):
                frameworks.select_framework(root=self.root, project=key)
        for header in ("id: other\nname: Demo", "id: demo\nname: ' '",
                       "id: demo\nid: demo\nname: Demo", "id: [", "name: Demo"):
            self.declare("demo", header)
            with self.subTest(header=header), self.assertRaises(ValueError):
                frameworks.select_framework(root=self.root, requested="demo")

    def test_listing_isolates_damage_and_selection_rejects_aliases(self):
        self.declare("broken", "id: [")
        self.declare("demo")
        self.assertEqual(frameworks.select_framework(root=self.root, requested="demo"), "demo")
        names, errors = frameworks.list_frameworks(root=self.root)
        self.assertEqual(names, {"demo": "Sample"})
        self.assertEqual(set(errors), {"broken.md"})
        # On case-insensitive volumes a second write would overwrite demo.md.
        if (self.pages / "DEMO.md").exists():
            (self.pages / "demo.md").rename(self.pages / "DEMO.md")
        else:
            self.declare("DEMO", "id: demo\nname: Alias")
        with self.assertRaises(ValueError):
            frameworks.select_framework(root=self.root, requested="demo")

    def test_installed_adapters_preserve_business_mapping(self):
        expected = {"tospec": "ToSpec", "openspec": "OpenSpec", "speckit": "Spec Kit"}
        for key, name in expected.items():
            with self.subTest(key=key):
                self.assertEqual(frameworks.framework_name(key), name)
                page = Path(__file__).resolve().parents[2] / "references/frameworks" / f"{key}.md"
                for term in ("spec.md", "design.md", "issues/", "evidence/", "来源版本",
                             "纵向", "多对多", "增量", "票内 Task", "暂停"):
                    self.assertIn(term, page.read_text())

    def test_missing_default_and_linked_installation(self):
        with self.assertRaises(ValueError):
            frameworks.select_framework(root=self.root)
        self.declare("tospec")
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            frameworks.select_framework(root=alias)
