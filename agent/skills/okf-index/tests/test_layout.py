"""Layout and registration checks for the okf-index skill scaffold."""

from pathlib import Path
import unittest


SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[2]

REQUIRED_FILES = [
    "SKILL.md",
    "agents/openai.yaml",
    "agents/grader.md",
    "evals/evals.json",
    "references/README.md",
    "references/workflow.md",
    "references/gates.md",
    "references/parameters.md",
    "references/index-schema.md",
    "references/trust-score.md",
    "references/gotchas.md",
    "references/anti-patterns.md",
]

SUITE_ENTRY = "okf-index|unittest:agent/skills/okf-index|full"


class OkfIndexLayoutTests(unittest.TestCase):
    def test_required_files_exist(self):
        missing = [f for f in REQUIRED_FILES if not (SKILL_DIR / f).is_file()]
        self.assertEqual([], missing, "missing files: %s" % missing)

    def test_skill_metadata_declares_name(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: okf-index", text)

    def test_skill_does_not_instruct_index_or_viz_writes(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("index.md", text)
        self.assertNotIn("viz.html", text)

    def test_suite_registry_registers_okf_index(self):
        text = (REPO_ROOT / "agent/scripts/tests/run.sh").read_text(encoding="utf-8")
        self.assertIn(SUITE_ENTRY, text)


if __name__ == "__main__":
    unittest.main()
