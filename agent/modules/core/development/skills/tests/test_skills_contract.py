from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from modules.core.development.skills import check_skill


class SkillTests(TestCase):
    def test_layout(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            root.mkdir()
            (root / "manifest.yaml").write_text("""schema_version: 1
kind: skill
name: demo
version: 2026.12.19.1
dependencies: {}
exports: {entry: SKILL.md}
distribution: {include: [SKILL.md]}
""")
            entry = root / "SKILL.md"
            with self.assertRaises(ValueError):
                check_skill(root)
            body = "---\nname: demo\ndescription: Demo\n---\n# Demo\n"
            entry.write_text(body)
            self.assertEqual(check_skill(root), ("skill", "demo"))
            for bad in (body + "# Duplicate", body.replace("demo","wrong"), "# Demo"):
                entry.write_text(bad)
                with self.assertRaises(ValueError):
                    check_skill(root)
