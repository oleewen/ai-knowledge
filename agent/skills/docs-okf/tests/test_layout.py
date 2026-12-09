"""Layout and registration checks for the merged docs-okf skill."""

from pathlib import Path
import unittest

from path_helpers import find_meta_root


SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = find_meta_root()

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

SUITE_ENTRY = "docs-okf|okf-tests:agent/skills/docs-okf|quick"
REMOVED_SKILL = "agent/skills/okf-index"


class OkfIndexLayoutTests(unittest.TestCase):
    def test_required_files_exist(self):
        missing = [f for f in REQUIRED_FILES if not (SKILL_DIR / f).is_file()]
        self.assertEqual([], missing, "missing files: %s" % missing)

    def test_skill_metadata_declares_name(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: docs-okf", text)

    def test_skill_does_not_instruct_retired_artifact_generation(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("generate_index.py", text)
        self.assertNotIn("visualize.py", text)

    def test_suite_registry_registers_docs_okf_only(self):
        text = (REPO_ROOT / "agent/scripts/tests/run.sh").read_text(encoding="utf-8")
        self.assertIn(SUITE_ENTRY, text)
        self.assertNotIn("okf-index|", text)

    def test_old_skill_directory_is_removed(self):
        self.assertFalse((REPO_ROOT / REMOVED_SKILL).exists())


if __name__ == "__main__":
    unittest.main()
