import tempfile
import unittest
from pathlib import Path

from agent.dev.testing.high_risk_acceptance import audit


class HighRiskAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def skill(self, name, capabilities=None, checklist=True):
        path = self.root / "agent/skills" / name
        path.mkdir(parents=True)
        body = f"kind: skill\nname: {name}\n"
        if capabilities is not None:
            body += "risk_capabilities:\n" + "".join(f"  - {item}\n" for item in capabilities)
        (path / "manifest.yaml").write_text(body, encoding="utf-8")
        if checklist:
            (path / "tests").mkdir()
            (path / "tests/ACCEPTANCE.md").write_text("真实任务验收\n", encoding="utf-8")
        return path

    def test_high_risk_requires_existing_checklist_and_normal_skill_does_not(self):
        path = self.skill("danger", ["data_overwrite"], checklist=False)
        self.skill("ordinary")
        findings = audit(self.root)
        self.assertEqual(len(findings), 1)
        self.assertIn("danger/tests/ACCEPTANCE.md", findings[0])
        (self.root / "agent/skills/danger/tests").mkdir()
        (self.root / "agent/skills/danger/tests/ACCEPTANCE.md").write_text("验收\n", encoding="utf-8")
        self.assertEqual(audit(self.root), [])

    def test_vocabulary_is_checked(self):
        self.skill("bad", ["misc"])
        self.assertTrue(any("misc" in item for item in audit(self.root)))

    def test_manifest_must_declare_list(self):
        path = self.skill("bad")
        (path / "manifest.yaml").write_text("kind: skill\nname: bad\nrisk_capabilities: data_overwrite\n")
        self.assertTrue(audit(self.root))




if __name__ == "__main__":
    unittest.main()
