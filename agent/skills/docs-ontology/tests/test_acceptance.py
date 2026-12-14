"""Checked-in acceptance matrix and retirement-gate contract tests."""
from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
REPO_ROOT = TESTS_DIR.parents[3]
SCRIPTS_DIR = SKILL_DIR / "scripts"
ACCEPTANCE = SKILL_DIR / "references/acceptance.md"
SKILL = SKILL_DIR / "SKILL.md"
CLI = SCRIPTS_DIR / "knowledge_ontology.py"

GENERATED_ROOT = REPO_ROOT / "agent/semantics/schema/ontology"
RETIREMENT_EVIDENCE = TESTS_DIR / "fixtures/retirement/evidence.json"
RETIREMENT_SCHEMA = TESTS_DIR / "fixtures/retirement/evidence.schema.json"
CONSUMER_ROOTS = (
    "zto-docs",
    "policy-charge-docs",
    "policy-docs",
    "policy-rebate-docs",
    "policy-rebate-estimate",
    "policy-spec",
    "policy-vas",
    "policy-vas-docs",
)

for path in (str(SCRIPTS_DIR), str(REPO_ROOT / "agent/scripts/tools"), str(TESTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from support import assert_json_schema  # noqa: E402

COMMANDS = ("schema", "build", "validate", "search", "entity", "neighbors", "path", "stats", "sparql")
STATUS_EXIT_CODES = {
    "PASS": 0,
    "NOT_APPLICABLE": 0,
    "LAYER_CROSS": 0,
    "FAIL": 1,
    "NOT_FOUND": 1,
    "UNVERIFIED": 2,
    "NOT_RUN": 2,
    "AMBIGUOUS": 3,
    "UNSUPPORTED": 3,
    "用法错误": 3,
}
REQUIRED_CASES = {
    "ONT-GENERATE": ("OK", 0),
    "ONT-SCHEMA": ("OK", 0),
    "ONT-PROFILE": ("PASS", 0),
    "ONT-MIGRATE-DRY-RUN": ("OK", 0),
    "ONT-BUILD": ("PASS", 0),
    "ONT-ATOMIC-FAIL": ("OK", 0),
    "ONT-SEARCH": ("PASS", 0),
    "ONT-ENTITY": ("PASS", 0),
    "ONT-NEIGHBORS": ("PASS", 0),
    "ONT-PATH": ("PASS", 0),
    "ONT-STATS": ("PASS", 0),
    "ONT-SPARQL": ("PASS", 0),
    "ONT-SPARQL-UNSUPPORTED": ("UNSUPPORTED", 3),
    "ONT-MISSING-DEPS": ("NOT_RUN", 2),
    "ONT-SHADOW": ("OK", 0),
    "ONT-RETIREMENT": ("BLOCKED", 0),
}


def _run(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", *(str(item) for item in args)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env=env,
    )


def _acceptance_text() -> str:
    if not ACCEPTANCE.is_file():
        raise AssertionError(f"missing acceptance matrix: {ACCEPTANCE}")
    return ACCEPTANCE.read_text(encoding="utf-8")


def _source_guard_state() -> dict[str, str]:
    files: set[Path] = set()
    for layer in ("company", "solution", "system", "application"):
        knowledge = REPO_ROOT / layer / "knowledge"
        if knowledge.is_dir():
            files.update(path for path in knowledge.rglob("*") if path.is_file())
    for relative in ("AGENTS.md", "INDEX-GUIDE.md"):
        files.add(REPO_ROOT / relative)
    for layer in ("company", "solution", "system", "application"):
        files.add(REPO_ROOT / layer / "INDEX-GUIDE.md")
    for generated in (GENERATED_ROOT, REPO_ROOT / "agent/semantics/ontology"):
        if generated.is_dir():
            files.update(path for path in generated.rglob("*") if path.is_file())
    return {
        path.relative_to(REPO_ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(files)
        if path.is_file()
    }


def _matrix_rows(text: str) -> dict[str, tuple[str, int]]:
    rows: dict[str, tuple[str, int]] = {}
    for line in text.splitlines():
        if not line.startswith("| `ONT-"):
            continue
        columns = [column.strip() for column in line.strip().strip("|").split("|")]
        if len(columns) < 5:
            continue
        case_id = columns[0].strip("`")
        expected = columns[3].strip("`")
        exit_match = re.search(r"`(\d+)`", columns[4])
        if exit_match:
            rows[case_id] = (expected, int(exit_match.group(1)))
    return rows


class AcceptanceMatrixTests(unittest.TestCase):
    def test_skill_documents_all_commands(self) -> None:
        help_result = _run(str(CLI), "--help")
        self.assertEqual(help_result.returncode, 0, help_result.stderr)

        listed = set(re.findall(r"^    ([a-z]+)\s{2,}", help_result.stdout, flags=re.MULTILINE))
        self.assertEqual(listed, set(COMMANDS))

        for command in COMMANDS:
            command_help = _run(str(CLI), command, "--help")
            self.assertEqual(command_help.returncode, 0, command_help.stderr)
            self.assertIn(f"usage: knowledge-ontology {command}", command_help.stdout)

        acceptance = _acceptance_text()
        documented = set(re.findall(r"^\| `([a-z]+)` \| `ONT-[A-Z-]+` \|$", acceptance, flags=re.MULTILINE))
        self.assertEqual(documented, set(COMMANDS))

        skill = SKILL.read_text(encoding="utf-8")
        for command in COMMANDS:
            self.assertRegex(skill, rf"\b{re.escape(command)}\b")

    def test_acceptance_documents_exit_codes(self) -> None:
        acceptance = _acceptance_text()
        documented: dict[str, int] = {}
        for line in acceptance.splitlines():
            match = re.match(r"^\| (.+) \| `(\d)` \|$", line)
            if not match:
                continue
            statuses = re.findall(r"`([^`]+)`", match.group(1))
            if "用法错误" in match.group(1):
                statuses.append("用法错误")
            for status in statuses:
                documented[status] = int(match.group(2))

        self.assertEqual(documented, STATUS_EXIT_CODES)
        self.assertEqual(_matrix_rows(acceptance), REQUIRED_CASES)

        missing_dependency_env = dict(os.environ)
        missing_dependency_env["PYTHONPATH"] = ""
        missing_dependency_env["PYTHONNOUSERSITE"] = "1"
        missing = subprocess.run(
            [sys.executable, "-S", "-B", str(CLI), "validate", "--json"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            env=missing_dependency_env,
        )
        self.assertEqual(missing.returncode, 2, missing.stdout + missing.stderr)
        self.assertEqual(json.loads(missing.stdout)["status"], "NOT_RUN")

        unsupported = _run(
            str(CLI),
            "sparql",
            "--query",
            "SELECT ?s WHERE { ?s ?p ?o FILTER(?s = <urn:test>) }",
            "--db-path",
            str(REPO_ROOT / ".missing-acceptance.sqlite3"),
            "--json",
        )
        self.assertEqual(unsupported.returncode, 3, unsupported.stdout + unsupported.stderr)
        self.assertEqual(json.loads(unsupported.stdout)["status"], "UNSUPPORTED")

        not_found = _run(
            str(CLI),
            "entity",
            "UNKNOWN-ACCEPTANCE",
            "--db-path",
            str(REPO_ROOT / ".missing-acceptance.sqlite3"),
            "--json",
        )
        self.assertEqual(not_found.returncode, 1, not_found.stdout + not_found.stderr)
        self.assertEqual(json.loads(not_found.stdout)["status"], "NOT_FOUND")

    def test_generate_acceptance_runs_in_isolated_repo_without_source_writes(self) -> None:
        acceptance = _acceptance_text()
        self.assertRegex(
            acceptance,
            r"\| `ONT-GENERATE` \|[^\n]*test_generate_acceptance_runs_in_isolated_repo_without_source_writes[^\n]*\|",
        )
        before = _source_guard_state()

        with tempfile.TemporaryDirectory(prefix="ontology-generate-acceptance-") as temp:
            temp_root = Path(temp)
            skill_root = temp_root / "agent/skills/docs-ontology"
            skill_root.mkdir(parents=True)
            shutil.copytree(SCRIPTS_DIR, skill_root / "scripts")
            ontology_root = temp_root / "agent/ontology"
            ontology_root.mkdir(parents=True)
            for name in ("schema.json", "schema.schema.json"):
                shutil.copy2(REPO_ROOT / "agent/ontology" / name, ontology_root / name)
            (temp_root / "agent/semantics/schema/ontology").mkdir(parents=True)

            result = subprocess.run(
                [sys.executable, "-B", str(skill_root / "scripts/generate.py"), "--perspective", "data"],
                cwd=str(temp_root),
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("[OK] vocabulary.ttl", result.stdout)
            self.assertIn("[OK] shapes.ttl", result.stdout)
            for relative in (
                "agent/semantics/schema/ontology/vocabulary.ttl",
                "agent/semantics/schema/ontology/shapes.ttl",
                "agent/semantics/ontology/profile.schema.json",
                "agent/semantics/ontology/capabilities.json",
            ):
                self.assertTrue((temp_root / relative).is_file(), relative)

        self.assertEqual(_source_guard_state(), before)

    def test_shadow_zero_blocking_differences_is_required(self) -> None:
        from ontology.shadow import ShadowDifference, ShadowFixture, ShadowReport, compare_engines

        fixture = TESTS_DIR / "fixtures/shadow/base"
        report = compare_engines(
            REPO_ROOT,
            REPO_ROOT,
            [ShadowFixture("acceptance", fixture, fixture)],
        )
        self.assertTrue(report.deterministic)
        self.assertTrue(report.retirement_ready)
        self.assertEqual(report.blocking_count, 0)
        self.assertTrue(report.ok)

        blocked = ShadowReport(
            fixtures=("acceptance",),
            differences=(ShadowDifference("identity", ("old",), ("new",), "identity mismatch"),),
            old_errors=(),
            new_errors=(),
            old_coverage={},
            new_coverage={},
            isolated=True,
            deterministic=True,
            retirement_ready=True,
        )
        self.assertFalse(blocked.ok)
        self.assertEqual(blocked.blocking_categories, frozenset({"identity"}))

        acceptance = _acceptance_text()
        for required in ("blocking_count=0", "retirement_ready=true", "deterministic=true", "ok=true"):
            self.assertIn(required, acceptance)

    def test_retirement_stays_blocked_without_consumer_closure(self) -> None:
        evidence = json.loads(RETIREMENT_EVIDENCE.read_text(encoding="utf-8"))
        schema = json.loads(RETIREMENT_SCHEMA.read_text(encoding="utf-8"))
        assert_json_schema(evidence, schema, schema)

        self.assertEqual(evidence["decision"], "BLOCKED")
        self.assertFalse(evidence["phase_5_deletion_authorized"])
        consumer = evidence["consumer_todos"]
        self.assertEqual(consumer["gate"], "blocked_by_consumer_todos")
        self.assertEqual(consumer["status"], "BLOCKED")
        self.assertEqual(consumer["closure_evidence"], [])
        repositories = consumer["repositories"]
        self.assertEqual(len(repositories), 8)
        self.assertEqual({item["root"] for item in repositories}, set(CONSUMER_ROOTS))
        for item in repositories:
            self.assertEqual(item["status"], "BLOCKED")
            self.assertEqual(item["contains"], "未授权执行")
            self.assertEqual(item["closure_evidence"], [])

        shadow = evidence["shadow"]
        self.assertEqual(shadow["gate"], "shadow_blocking_differences")
        self.assertEqual(shadow["status"], "BLOCKED")
        self.assertIsNone(shadow["full_repository_report"])
        self.assertFalse(shadow["approved"])
        self.assertEqual(shadow["closure_evidence"], [])

        acceptance = _acceptance_text()
        self.assertIn("phase-5-deletion: NOT_AUTHORIZED", acceptance)
        self.assertIn("完成退役", acceptance)
        self.assertIn("fixtures/retirement/evidence.json", acceptance)
        self.assertTrue((REPO_ROOT / "agent/skills/docs-okf/SKILL.md").is_file())
        self.assertIn("<!-- docs-okf:agents:begin -->", (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
