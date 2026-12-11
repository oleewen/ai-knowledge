"""Shadow comparison tests for the frozen docs-okf and docs-ontology engines."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[3]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
for path in (str(SCRIPTS_DIR), str(REPO_ROOT / "agent/scripts/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology import shadow as shadow_module  # noqa: E402
from ontology.shadow import ShadowFixture, compare_engines  # noqa: E402

FIXTURES = TESTS_DIR / "fixtures/shadow"
BASE = FIXTURES / "base"
RELATIONS = FIXTURES / "business-relations"


def _copy_fixture(source: Path, destination: Path) -> Path:
    shutil.copytree(source, destination)
    return destination


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError("fixture text not found: %s" % old)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


class ShadowComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.match_report = compare_engines(
            REPO_ROOT,
            REPO_ROOT,
            [ShadowFixture("match", BASE, BASE)],
        )

    def test_entity_sets_match(self) -> None:
        self.assertTrue(self.match_report.ok)
        self.assertFalse(self.match_report.differences_for("identity"))

    def test_relation_sets_match(self) -> None:
        self.assertEqual(self.match_report.blocking_count, 0)
        self.assertFalse(self.match_report.differences_for("relations"))

    def test_section_sets_match(self) -> None:
        self.assertFalse(self.match_report.differences_for("sections"))

    def test_fts_hits_match(self) -> None:
        self.assertFalse(self.match_report.differences_for("fts"))

    def test_trust_results_match(self) -> None:
        trust_differences = self.match_report.differences_for("trust")
        self.assertTrue(trust_differences)
        self.assertTrue(all(item.waived for item in trust_differences))
        self.assertIn("trust", self.match_report.raw_blocking_categories)
        self.assertNotIn("trust", self.match_report.blocking_categories)
        self.assertEqual(len(self.match_report.waivers), 1)

    def test_identity_difference_blocks_retirement(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-identity-") as temp:
            root = Path(temp)
            new_repo = _copy_fixture(BASE, root / "new")
            _replace(
                new_repo / "docs/knowledge/business/VC-SHADOW-01.md",
                "full_id: VC-SHADOW-01",
                "full_id: VC-SHADOW-02",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("identity", BASE, new_repo)],
            )
        self.assertIn("identity", report.blocking_categories)
        self.assertTrue(report.differences_for("identity"))

    def test_relation_difference_blocks_retirement(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-relation-") as temp:
            root = Path(temp)
            old_repo = _copy_fixture(RELATIONS, root / "old")
            new_repo = _copy_fixture(RELATIONS, root / "new")
            _replace(
                old_repo / "docs/knowledge/business/BD-SHADOW-01.md",
                "- supports_to: VC-SHADOW-01\n",
                "",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("relation", old_repo, new_repo)],
            )
        self.assertIn("relations", report.blocking_categories)
        self.assertTrue(report.differences_for("relations"))

    def test_section_wording_is_non_blocking(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-section-wording-") as temp:
            root = Path(temp)
            new_repo = _copy_fixture(BASE, root / "new")
            _replace(
                new_repo / "docs/knowledge/business/VC-SHADOW-01.md",
                "matching fixture body",
                "reworded fixture body",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("section-wording", BASE, new_repo)],
            )
        section_differences = report.differences_for("sections")
        self.assertTrue(section_differences)
        self.assertTrue(all(not item.blocking for item in section_differences))
        self.assertNotIn("sections", report.blocking_categories)

    def test_multiword_fts_uses_actual_query_semantics(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-fts-multiword-") as temp:
            root = Path(temp)
            old_repo = _copy_fixture(BASE, root / "old")
            new_repo = _copy_fixture(BASE, root / "new")
            for repo in (old_repo, new_repo):
                _replace(
                    repo / "docs/knowledge/business/VC-SHADOW-01.md",
                    "Shadowneedle matching fixture body.",
                    "alpha bridge beta",
                )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("fts-multiword", old_repo, new_repo, ("alpha beta",))],
            )
        self.assertIn("fts", report.blocking_categories)
        self.assertTrue(report.differences_for("fts"))

    def test_root_whitelist_design_and_index_are_compared(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-fts-root-") as temp:
            root = Path(temp)
            old_repo = _copy_fixture(BASE, root / "old")
            new_repo = _copy_fixture(BASE, root / "new")
            (new_repo / "docs/DESIGN.md").write_text("# Design\n\ndesignneedle root body.\n", encoding="utf-8")
            (new_repo / "docs/INDEX-GUIDE.md").write_text("# Index\n\nindexneedle root body.\n", encoding="utf-8")
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("fts-root", old_repo, new_repo, ("designneedle", "indexneedle"))],
            )
        self.assertIn("fts", report.blocking_categories)
        fts_values = "\n".join(item for diff in report.differences_for("fts") for item in diff.new)
        self.assertIn("DESIGN.md", fts_values)
        self.assertIn("INDEX-GUIDE.md", fts_values)

    def test_missing_now_is_not_retirement_ready(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-no-now-") as temp:
            root = Path(temp)
            fixture = _copy_fixture(BASE, root / "fixture")
            shadow_json = fixture / "shadow.json"
            import json

            data = json.loads(shadow_json.read_text(encoding="utf-8"))
            data.pop("now")
            shadow_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("no-now", fixture, fixture)],
            )
        self.assertFalse(report.deterministic)
        self.assertFalse(report.retirement_ready)
        self.assertFalse(report.ok)

    def test_fixed_now_is_cross_run_stable(self) -> None:
        first = compare_engines(REPO_ROOT, REPO_ROOT, [ShadowFixture("stable", BASE, BASE)])
        second = compare_engines(REPO_ROOT, REPO_ROOT, [ShadowFixture("stable", BASE, BASE)])
        self.assertTrue(first.retirement_ready)
        self.assertEqual(first.to_dict(), second.to_dict())

    def test_legacy_identity_difference_emits_raw_trust_block(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-raw-trust-") as temp:
            root = Path(temp)
            fixture = _copy_fixture(BASE, root / "fixture")
            shadow_json = fixture / "shadow.json"
            import json

            data = json.loads(shadow_json.read_text(encoding="utf-8"))
            data["trust_identity_waivers"] = []
            shadow_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("raw-trust", fixture, fixture)],
            )
        self.assertIn("trust", report.raw_blocking_categories)
        self.assertIn("trust", report.blocking_categories)
        self.assertEqual(report.waivers, ())

    def test_section_add_delete_uses_section_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-section-add-delete-") as temp:
            root = Path(temp)
            old_repo = _copy_fixture(BASE, root / "old")
            new_repo = _copy_fixture(BASE, root / "new")
            path = new_repo / "docs/knowledge/business/VC-SHADOW-01.md"
            path.write_text(
                path.read_text(encoding="utf-8") + "\n## Added Section\n\nsectionneedle addition.\n",
                encoding="utf-8",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("section-add-delete", old_repo, new_repo)],
            )
        section_differences = report.differences_for("sections")
        self.assertTrue(section_differences)
        self.assertTrue(all(not item.blocking for item in section_differences))
        self.assertIn("source_hash", section_differences[0].detail)

    def test_search_failure_blocks_retirement(self) -> None:
        captured: list[tuple[str, ...]] = []
        real_run = shadow_module._run

        def fail_search(command: tuple[str, ...], cwd: Path):
            if "search" in command:
                captured.append(command)
                query = command[-1]
                return shadow_module._Outcome(
                    False,
                    2,
                    {"status": "UNSUPPORTED", "error": "forced search failure: %s" % query},
                    "forced search failure",
                )
            return real_run(command, cwd)

        with tempfile.TemporaryDirectory(prefix="shadow-search-failure-") as temp:
            root = Path(temp)
            fixture = _copy_fixture(BASE, root / "fixture")
            shadow_json = fixture / "shadow.json"
            import json

            data = json.loads(shadow_json.read_text(encoding="utf-8"))
            data["queries"] = ["--bad-query"]
            shadow_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with mock.patch.object(shadow_module, "_run", side_effect=fail_search):
                report = compare_engines(
                    REPO_ROOT,
                    REPO_ROOT,
                    [ShadowFixture("search-failure", fixture, fixture, ("--bad-query",))],
                )
        self.assertTrue(captured)
        for command in captured:
            delimiter = command.index("--")
            self.assertEqual(command[delimiter + 1], "--bad-query")
        self.assertTrue(report.search_errors)
        self.assertIn("fts", report.blocking_categories)
        self.assertFalse(report.retirement_ready)
        self.assertFalse(report.ok)
        self.assertTrue(any("--bad-query" in item for item in report.search_errors))
        self.assertTrue(any("forced search failure" in item for item in report.search_errors))

    def test_fts_difference_blocks_retirement(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-fts-") as temp:
            root = Path(temp)
            new_repo = _copy_fixture(BASE, root / "new")
            _replace(
                new_repo / "docs/knowledge/business/VC-SHADOW-01.md",
                "Shadowneedle",
                "Otherneedle",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("fts", BASE, new_repo)],
            )
        self.assertIn("fts", report.blocking_categories)
        self.assertTrue(report.differences_for("fts"))

    def test_trust_difference_blocks_retirement(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-trust-") as temp:
            root = Path(temp)
            new_repo = _copy_fixture(BASE, root / "new")
            _replace(
                new_repo / "docs/knowledge/business/VC-SHADOW-01.md",
                '"2026-12-01T00:00:00+08:00"',
                '"2020-01-01T00:00:00+08:00"',
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("trust", BASE, new_repo)],
            )
        self.assertIn("trust", report.blocking_categories)
        self.assertTrue(report.differences_for("trust"))

    def test_error_and_coverage_differences_are_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-error-") as temp:
            root = Path(temp)
            old_repo = _copy_fixture(RELATIONS, root / "old")
            new_repo = _copy_fixture(RELATIONS, root / "new")
            _replace(
                new_repo / "docs/knowledge/business/BSD-SHADOW-01.md",
                "- parent: BD-SHADOW-01\n",
                "",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("error", old_repo, new_repo)],
            )
        categories = {item.category for item in report.differences}
        self.assertIn("errors", categories)
        self.assertIn("coverage", categories)
        self.assertTrue(report.old_errors != report.new_errors)
        self.assertTrue(report.old_coverage != report.new_coverage)
        self.assertTrue(all(isinstance(value, str) for value in report.old_coverage.values()))
        self.assertTrue(all(isinstance(value, str) for value in report.new_coverage.values()))

    def test_engine_resolution_accepts_installed_agent_tree(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-installed-engine-") as temp:
            root = Path(temp)
            okf_script = root / "skills/docs-okf/scripts/okf-index"
            ontology_script = root / "skills/docs-ontology/scripts/knowledge_ontology.py"
            okf_script.parent.mkdir(parents=True)
            ontology_script.parent.mkdir(parents=True)
            okf_script.write_text("", encoding="utf-8")
            ontology_script.write_text("", encoding="utf-8")
            old_engine = shadow_module._resolve_engine(root, "okf")
            new_engine = shadow_module._resolve_engine(root, "ontology")
        self.assertEqual(old_engine.script, okf_script.resolve())
        self.assertEqual(new_engine.script, ontology_script.resolve())

    def test_isolated_copy_does_not_touch_navigation_or_sources(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-isolation-") as temp:
            root = Path(temp)
            source = _copy_fixture(BASE, root / "source")
            index_guide = "# Shadow INDEX\n\nsentinel-index\n"
            agents = "# Shadow AGENTS\n\nsentinel-agents\n"
            (source / "INDEX-GUIDE.md").write_text(index_guide, encoding="utf-8")
            (source / "AGENTS.md").write_text(agents, encoding="utf-8")
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("isolation", source, source)],
            )
            self.assertEqual((source / "INDEX-GUIDE.md").read_text(encoding="utf-8"), index_guide)
            self.assertEqual((source / "AGENTS.md").read_text(encoding="utf-8"), agents)
            self.assertFalse((source / "docs/.knowledge-index").exists())
        self.assertTrue(report.isolated)
        self.assertEqual(report.navigation_writes, ())


    def test_blocking_difference_is_never_retirement_ready(self) -> None:
        with tempfile.TemporaryDirectory(prefix="shadow-retirement-ready-") as temp:
            root = Path(temp)
            new_repo = _copy_fixture(BASE, root / "new")
            _replace(
                new_repo / "docs/knowledge/business/VC-SHADOW-01.md",
                "full_id: VC-SHADOW-01",
                "full_id: VC-SHADOW-02",
            )
            report = compare_engines(
                REPO_ROOT,
                REPO_ROOT,
                [ShadowFixture("retirement-ready", BASE, new_repo)],
            )
        self.assertGreater(report.blocking_count, 0)
        self.assertTrue(report.isolated)
        self.assertTrue(report.deterministic)
        self.assertFalse(report.retirement_ready)
        self.assertFalse(report.ok)

    def test_report_property_requires_zero_blocking(self) -> None:
        from ontology.shadow import ShadowDifference, ShadowReport

        report = ShadowReport(
            fixtures=("fixture",),
            differences=(ShadowDifference("identity", ("old",), ("new",), "identity mismatch"),),
            old_errors=(),
            new_errors=(),
            old_coverage={},
            new_coverage={},
            isolated=True,
            deterministic=True,
            retirement_ready=True,
        )
        self.assertEqual(report.blocking_count, 1)
        self.assertFalse(report.ok)


if __name__ == "__main__":
    unittest.main()
