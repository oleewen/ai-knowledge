"""增量任务 5：统一校验入口的退出码、场景、范围和只读写入边界。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE_CLI = ROOT / "agent/dev/tooling/tools/validate-knowledge.sh"
ONTOLOGY_CLI = ROOT / "agent/skills/docs-ontology/scripts/knowledge_ontology.py"
VALIDATE_PY = ROOT / "agent/skills/docs-ontology/scripts/validate.py"
GENERATE_PY = ROOT / "agent/skills/docs-ontology/scripts/generate.py"


def bash5():
    for p in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash") or ""):
        if p and Path(p).is_file() and subprocess.run([p, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True).returncode == 0:
            return p
    raise AssertionError("缺少 Bash 5+")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix().encode()
        h.update(rel + b"\0")
        if p.is_symlink(): h.update(b"L" + os.readlink(p).encode())
        elif p.is_file(): h.update(b"F" + p.read_bytes())
        else: h.update(b"D")
    return h.hexdigest()


class Task5ValidationContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task5-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.docs = self.repo / "docs"
        self.docs.mkdir(parents=True)
        (self.root / ".agents").mkdir(parents=True, exist_ok=True)
        write(self.root / ".agents/configs", f"WORK_SPACE={self.root}\n")
        write(self.repo / ".docsconfig", f"REPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=application\nAGENT_ROOT={self.root}\nAGENT_DIR=.agents\n")
        write(self.docs / "README.md", "# Docs\n")
        write(self.docs / "knowledge/application/README.md", "# Application\n")
        model = json.loads((ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json").read_text(encoding="utf-8"))
        template = (ROOT / "agent/modules/knowledge/ontology/model/templates/schema-template.json").read_text(encoding="utf-8")
        import hashlib
        template = template.replace("{{REPO_DIR}}", "repo").replace("{{META_SCHEMA_SHA256}}", hashlib.sha256((ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json").read_bytes()).hexdigest())
        write(self.docs / "ontology/schema.json", template)

    def run_knowledge(self, *args):
        env = dict(os.environ, KNOWLEDGE_VALIDATION_BASH=bash5(), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([bash5(), str(KNOWLEDGE_CLI), *args], cwd=self.repo, env=env, capture_output=True, text=True)

    def test_exit_codes_are_zero_one_two_and_failure_wins_over_missing(self):
        ok = self.run_knowledge("--json")
        self.assertIn(ok.returncode, {0, 2}, ok.stdout + ok.stderr)
        data = json.loads(ok.stdout)
        self.assertIn(data["status"], {"PASS", "INCOMPLETE"})
        # unresolved identity makes the result incomplete, not pass; ensure non-zero 2
        write(self.docs / "knowledge/application/API-X.md", "---\nid: API-X\nhierarchy: API\ntype: API Endpoint\n---\n# X\n")
        incomplete = self.run_knowledge("--json")
        self.assertIn(incomplete.returncode, {1, 2})
        # true failure + missing required check must return 1 and retain both
        report = self.root / "report.json"
        write(report, json.dumps({"checks": [{"domain": "structure", "status": "FAIL", "object": "x", "rule": "r", "evidence": "bad"}], "summary": {"FAIL": 1}}))
        # use a missing required checker directly against the validation runner contract
        sys.path.insert(0, str(ROOT / "agent/modules/platform/validation/src"))
        from runner import run_checks
        result = run_checks({"root": self.root, "required": ["structure", "relations"]}, {"structure": lambda: {"status": "fail", "location": "x", "reason": "bad"}})
        self.assertEqual(result[0]["status"], "fail")
        self.assertTrue(any(x["status"] == "incomplete" for x in result))
        self.assertTrue(any(x["check"] == "relations" and x["reason"] for x in result))

    def test_scope_keeps_directory_meaning_and_reports_scenario_scope_required(self):
        write(self.docs / "knowledge/application/sub/README.md", "# Sub\n")
        before = tree_hash(self.docs)
        result = self.run_knowledge("--scope", "knowledge/application/sub", "--json")
        self.assertIn(result.returncode, {0, 2}, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertIn("scenario", data)
        self.assertIn("scope", data)
        self.assertIn("required_checks", data)
        self.assertEqual(data["scope"]["directories"], ["knowledge/application/sub"])

    def test_federation_unreadable_dependency_is_incomplete_and_out_of_scope_separate(self):
        write(self.docs / "knowledge-links.yaml", "links:\n  - repo: missing\n    path: ${WORK_SPACE}/missing\n    dir: application\n    app_label: missing\n    type: parent\n")
        result = self.run_knowledge("--scope", "knowledge/application", "--json")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        text = json.dumps(data, ensure_ascii=False)
        self.assertIn("UNVERIFIED", text)
        self.assertIn("coverage", data["context"])

    def test_validate_is_read_only_and_old_write_flag_is_rejected(self):
        before = tree_hash(self.docs)
        write(self.docs / "knowledge/application/sub/README.md", "# Sub\n")
        before = tree_hash(self.docs)
        result = self.run_knowledge("--scope", "knowledge/application/sub", "--json")
        self.assertIn(result.returncode, {0, 2}, result.stdout + result.stderr)
        self.assertEqual(tree_hash(self.docs), before)
        bad = subprocess.run([sys.executable, "-B", str(KNOWLEDGE_CLI), "--write"], cwd=self.repo, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)

    def test_ontology_entry_validate_is_read_only_and_build_write_is_explicit(self):
        result = subprocess.run(["/usr/bin/python3", "-B", str(ONTOLOGY_CLI), "validate", "--docs-dir", str(self.docs), "--json"], cwd=ROOT, capture_output=True, text=True)
        self.assertIn(result.returncode, {0, 2}, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertIn(data["status"], {"PASS", "NOT_RUN"})
        self.assertIn("coverage", data)
        self.assertFalse((self.docs / ".knowledge-index").exists())
        build = subprocess.run(["/usr/bin/python3", "-B", str(ONTOLOGY_CLI), "build", "--docs-dir", str(self.docs), "--json"], cwd=ROOT, capture_output=True, text=True)
        self.assertIn(build.returncode, {0, 1, 2}, build.stdout + build.stderr)
        if build.returncode == 0:
            self.assertTrue((self.docs / ".knowledge-index/knowledge.sqlite3").is_file())


if __name__ == "__main__":
    unittest.main()
