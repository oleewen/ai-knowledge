import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LEDGER = ROOT / "agent/dev/evaluation/migrations/model-evaluation-retirement.md"


class RetirementLedgerTests(unittest.TestCase):
    def test_every_legacy_case_and_scenario_has_one_mapping(self):
        text = LEDGER.read_text(encoding="utf-8")
        case_rows = text.split("## 隔离行为场景", 1)[0]
        mapped_cases = re.findall(r"^\| ([^|]+) \| ([^|]+) \| (.+) \|$", case_rows, re.M)
        mapped_cases = [row for row in mapped_cases if row[0].strip() != "Skill"]
        source_cases = []
        for path in sorted((ROOT / "agent/skills").glob("*/evals/evals.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                rows = data
            else:
                rows = [item for value in data.values() if isinstance(value, list) for item in value
                        if isinstance(item, dict)]
            source_cases.extend((path.parent.parent.name, item["id"]) for item in rows)
        actual_cases = [(skill.strip(), case_id.strip()) for skill, case_id, _ in mapped_cases]
        self.assertEqual(actual_cases, source_cases)
        self.assertTrue(all(destination.strip() for _, _, destination in mapped_cases))

        scenarios = json.loads((ROOT / "agent/dev/testing/behavior-evals/scenarios.json").read_text())
        scenario_rows = text.split("## 隔离行为场景", 1)[1]
        actual_scenarios = re.findall(r"^\| ([^|]+) \| (.+) \|$", scenario_rows, re.M)
        actual_scenarios = [row for row in actual_scenarios if row[0].strip() != "场景 ID"]
        self.assertEqual([key.strip() for key, _ in actual_scenarios], [item["id"] for item in scenarios])
        self.assertTrue(all(value.strip() for _, value in actual_scenarios))


if __name__ == "__main__":
    unittest.main()
