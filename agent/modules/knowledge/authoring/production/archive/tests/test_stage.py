import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))
from modules.knowledge.authoring.production.archive import stage


class StageTests(unittest.TestCase):
    def test_stage_links_and_verified_reuse(self):
        links = {"FR-1": ["FT-A", "FT-B#R1"], "FR-2": ["FT-A"]}
        plan = stage.preview(links, ["UC-A", "BR-B", "AC-001"], verified={"UC-A", "BR-B"})
        self.assertEqual(plan["links"], links)
        self.assertEqual(plan["reuse"], ["UC-A", "BR-B"])
        self.assertEqual(stage.preview({}, ["UC-A"])["candidates"], ["UC-A"])
        with self.assertRaises(ValueError):
            stage.preview({"FR-1": ["AC-001"]}, [])

    def setUp(self):
        self.fact = dict(subject="APP-A/MS-B/AS-C", scope="refund", version="1",
                         effective="2026-01-01", verified_at="2026-01-02",
                         recorded_at="2026-01-03", evidence="legacy.py:42",
                         kind="current", value="315s", capability="AC-A")

    def test_reverse_engineering_and_replay(self):
        fact = self.fact
        for incomplete in (dict(fact, capability=None), dict(fact, subject="AS-C")):
            self.assertEqual(stage.reconcile([], [incomplete])["candidates"], [incomplete])
        self.assertEqual(stage.reconcile([], [fact])["add"], [fact])
        self.assertEqual(stage.reconcile([fact], [fact])["add"], [])

    def test_semantics_and_conflicts(self):
        rule = dict(self.fact, kind="requirement", value="300s", evidence="SR-A#limit")
        current = dict(self.fact, requirement="SR-A#limit")
        target = dict(self.fact, kind="target", value="250s", evidence="approval-3")
        self.assertEqual(stage.reconcile([rule], [current, target])["add"], [current, target])
        other = dict(current, value="290s")
        self.assertEqual(stage.reconcile([current], [other])["add"], [])
        self.assertEqual(stage.reconcile([], [current, other])["conflicts"], [current, other])
        for key in ("scope", "version", "effective", "verified_at", "recorded_at", "evidence"):
            partial = dict(current)
            del partial[key]
            self.assertEqual(stage.reconcile([], [partial])["candidates"], [partial])

    def test_stage_preview_rejects_invalid_clause_hosts(self):
        import json
        import subprocess
        cli = Path(__file__).resolve().parents[6] / "skills/kn-archive/scripts/archive.py"
        for target in ("UNKNOWN-A#R1", "AC-001#1", "AS-C#R1", "MS-B#R1",
                       "MS-B/API-C#R1", "MS-B/APP-A/AS-C#R1", "APP-A/FT-A#R1"):
            with self.subTest(target=target):
                data = {"links": {"FR-1": [target]}}
                result = subprocess.run([sys.executable, cli, "stage-preview"],
                                        input=json.dumps(data), text=True, capture_output=True)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.strip())

    def test_complete_clause_hosts_preserve_links(self):
        links = {"FR-1": ["FT-A#R1", "SR-A#limit", "APP-A/MS-B#R1",
                          "APP-A/MS-B/AS-C#R1", "APP-A/MS-B/API-C#R1"]}
        self.assertEqual(stage.preview(links, [])["links"], links)

    def test_archive_cli_blocks_conflicts(self):
        import json
        import subprocess
        cli = Path(__file__).resolve().parents[6] / "skills/kn-archive/scripts/archive.py"
        data = {"existing": [self.fact], "incoming": [dict(self.fact, value="5s")]}
        result = subprocess.run([sys.executable, cli, "stage-preview"],
                                input=json.dumps(data), text=True, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        plan = json.loads(result.stdout)
        self.assertFalse(plan["writes"])
        self.assertEqual(plan["add"], [])
        self.assertEqual(len(plan["conflicts"]), 2)

    def test_installed_scope_matches_navigation(self):
        from modules.knowledge.indexing import navigation
        assets = Path(navigation.__file__).parent / "assets/index-guide-templates"
        for layer, expected in {
            "business": "DC SCN BP ACT RR BO BR BE PL",
            "system": "BC AGG AB EVT PD PM FT UC SR SYS SC APP MS AC DD DS ENT",
            "application": "DE VO DMS AS API TBL PDS MW CMP",
        }.items():
            types = " / ".join(expected.split())
            self.assertIn(types, navigation.scope_note(layer))
            self.assertIn(types, (assets / (layer + ".md")).read_text())

    def test_example_handoff(self):
        root = Path(__file__).resolve().parents[7]
        system = root / "system/knowledge"
        self.assertFalse(list(system.rglob("FR-*.md")))
        self.assertIn("FT-EXAMPLE", next(system.rglob("UC-EXAMPLE.md")).read_text())
        self.assertIn("AS-EXAMPLE", next((root / "application/knowledge").rglob("API-EXAMPLE.md")).read_text())

    def test_acceptance_is_never_a_clause_host(self):
        with self.assertRaises(ValueError):
            stage.preview({"FR-1": ["AC-001#1"]}, [])

    def test_multiple_capabilities_do_not_conflict(self):
        other = dict(self.fact, capability="AC-B")
        self.assertEqual(stage.reconcile([self.fact], [other])["add"], [other])
