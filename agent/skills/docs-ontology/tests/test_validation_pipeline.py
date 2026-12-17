"""Direct validation and atomic pipeline contracts."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR), str(REPO_ROOT / "agent/dev/tooling/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.pipeline import build_database, validate_direct
from ontology.status import ValidationStatus


def write_entity(root: Path) -> Path:
    doc_root = root / "company"
    knowledge = doc_root / "knowledge"
    knowledge.mkdir(parents=True)
    path = knowledge / "VC-A" / "VC-A.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "---\nontology:\n  version: 1\n  id: VC-A\n  type: Value Chain\n"
        "  title: A\n  description: A\n  tags: [business, VC]\n"
        "  timestamp: 2026-12-10T00:00:00+08:00\n  hierarchy: VC\n---\n# A\n",
        encoding="utf-8",
    )
    return doc_root


class ValidationPipelineTests(unittest.TestCase):
    def test_zero_entities_is_not_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            doc_root = root / "company"
            (doc_root / "knowledge").mkdir(parents=True)
            report = validate_direct({
                "repo_root": root,
                "doc_root": doc_root,
                "knowledge_root": doc_root / "knowledge",
            })
        self.assertEqual(report.status, ValidationStatus.NOT_RUN)
        self.assertEqual(report.exit_code, 2)

    def test_missing_rdflib_is_not_run_exit_2(self):
        with mock.patch("ontology.pipeline.dependencies_available", return_value=(False, ["rdflib"])):
            report = validate_direct({"repo_root": REPO_ROOT})
        self.assertEqual(report.status, ValidationStatus.NOT_RUN)
        self.assertEqual(report.exit_code, 2)
        self.assertIn("DEPENDENCY_MISSING", "\n".join(report.messages))

    def test_missing_pyyaml_is_not_run_exit_2(self):
        with mock.patch("ontology.pipeline.dependencies_available", return_value=(False, ("yaml",))):
            report = validate_direct({"repo_root": REPO_ROOT})
        self.assertEqual(report.status, ValidationStatus.NOT_RUN)
        self.assertEqual(report.exit_code, 2)
        self.assertIn("DEPENDENCY_MISSING", "\n".join(report.messages))
        self.assertIn("yaml", "\n".join(report.messages))

    def test_delete_sqlite_does_not_change_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            doc_root = write_entity(root)
            config = {
                "repo_root": root,
                "doc_root": doc_root,
                "knowledge_root": doc_root / "knowledge",
            }
            first = validate_direct(config)
            database = doc_root / ".knowledge-index" / "knowledge.sqlite3"
            database.parent.mkdir(parents=True, exist_ok=True)
            database.write_bytes(b"not a database")
            second = validate_direct(config)
            database.unlink()
            third = validate_direct(config)
        self.assertEqual(first.status, second.status)
        self.assertEqual(first.status, third.status)

    def test_failed_pipeline_preserves_previous_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            doc_root = write_entity(root)
            config = {
                "repo_root": root,
                "doc_root": doc_root,
                "knowledge_root": doc_root / "knowledge",
            }
            database = doc_root / ".knowledge-index" / "knowledge.sqlite3"
            built = build_database(config)
            self.assertEqual(built.status, ValidationStatus.PASS)
            before = database.read_bytes()
            with mock.patch("ontology.pipeline.persist_build", side_effect=RuntimeError("write failed")):
                with self.assertRaises(RuntimeError):
                    build_database(config)
            self.assertEqual(database.read_bytes(), before)

    def _missing_yaml_environment(self, blocker: Path) -> dict:
        blocker.mkdir(parents=True, exist_ok=True)
        (blocker / "sitecustomize.py").write_text(
            "import sys\n"
            "class _BlockYaml:\n"
            "    def find_spec(self, fullname, path=None, target=None):\n"
            "        if fullname == 'yaml' or fullname.startswith('yaml.'):\n"
            "            raise ModuleNotFoundError('No module named yaml')\n"
            "        return None\n"
            "sys.meta_path.insert(0, _BlockYaml())\n",
            encoding="utf-8",
        )
        values = os.environ.copy()
        existing = values.get("PYTHONPATH", "")
        values["PYTHONPATH"] = os.pathsep.join(
            item for item in (
                str(blocker),
                str(SCRIPTS_DIR),
                str(REPO_ROOT / "agent/dev/tooling/tools"),
                existing,
            ) if item
        )
        values["KNOWLEDGE_PYTHON"] = sys.executable
        values["DOCS_ONTOLOGY_JSON"] = "1"
        return values

    def test_missing_pyyaml_python_gate_is_not_run_json_exit_2(self):
        with tempfile.TemporaryDirectory() as temporary:
            env = self._missing_yaml_environment(Path(temporary) / "blocker")
            completed = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "validate.py"), "--json"],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        payload = json.loads(completed.stdout)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(payload["status"], "NOT_RUN")
        self.assertEqual(payload["error_code"], "DEPENDENCY_MISSING")
        self.assertIn("yaml", payload["missing"])
        self.assertNotIn("ImportError", completed.stdout + completed.stderr)

    def test_missing_pyyaml_shell_gate_is_not_run_json_exit_2(self):
        with tempfile.TemporaryDirectory() as temporary:
            env = self._missing_yaml_environment(Path(temporary) / "blocker")
            completed = subprocess.run(
                [str(REPO_ROOT / "agent/dev/tooling/tools/validate-ontology.sh")],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        payload = json.loads(completed.stdout)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(payload["status"], "NOT_RUN")
        self.assertEqual(payload["error_code"], "DEPENDENCY_MISSING")
        self.assertNotIn("ImportError", completed.stdout + completed.stderr)



if __name__ == "__main__":
    unittest.main()
