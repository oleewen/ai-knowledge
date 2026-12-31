import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class QualityReplay(unittest.TestCase):
    def test_capability_handoffs_resolve(self):
        directory = ROOT / "references/capabilities"
        for name in ("testing", "review", "impact-analysis"):
            page = directory / f"{name}.md"
            links = re.findall(r"\]\(([^)#]+)", page.read_text())
            self.assertTrue(links, name)
            for link in links:
                self.assertTrue((directory / link).is_file(), link)

    def test_permission_replay_requires_distinct_reviewers(self):
        cases = json.loads((ROOT / "evals/quality.json").read_text())["evals"]
        scenarios = {case["id"]: case for case in cases}
        self.assertEqual(len(scenarios), len(cases))
        for scenario in ("denied", "collision", "leak", "isolated", "regular"):
            case = scenarios[scenario]
            roles = case["contexts"]
            reviewers = {roles["standards"], roles["behavior"]}
            forbidden = {roles["implementer"], roles["acceptance"]}
            required = 2 if case["risk"] == "high" else 1
            allowed = (case["delegation"] and not case["shared_findings"]
                       and len(reviewers) >= required
                       and reviewers.isdisjoint(forbidden))
            self.assertEqual(allowed, case["admit_review"], scenario)
