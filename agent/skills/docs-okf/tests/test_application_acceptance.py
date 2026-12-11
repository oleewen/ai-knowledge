"""End-to-end acceptance tests for the application knowledge example."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.cli import main  # noqa: E402

from path_helpers import find_meta_root, real_agent

REAL_AGENT = real_agent()
SOURCE_DOC_ROOT = find_meta_root() / "application" / "knowledge"
FORBIDDEN_BUNDLE_NAMES = ("index.md", "log.md", "viz.html")
FORBIDDEN_BUNDLE_FILES = ("bundle.json", "okf.yaml")


class ApplicationAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="okf-index-application-")
        cls.base = Path(cls._tmp.name)
        cls.repo = cls.base / "application-repo"
        cls.doc_root = cls.repo / "application"
        cls.knowledge_root = cls.doc_root / "knowledge"
        cls.knowledge_root.mkdir(parents=True)
        shutil.copytree(
            SOURCE_DOC_ROOT,
            cls.knowledge_root,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(".knowledge-index"),
        )

        cls.agent_root = cls.base / "agent-root"
        cls.agent_tree = cls.agent_root / ".agents"
        cls.agent_tree.mkdir(parents=True)
        (cls.agent_tree / "skills").symlink_to(REAL_AGENT / "skills", target_is_directory=True)
        (cls.agent_tree / "scripts").symlink_to(REAL_AGENT / "scripts", target_is_directory=True)
        workspace = cls.base / "ws"
        workspace.mkdir()
        (cls.agent_tree / "configs").write_text(
            "WORK_SPACE=%s\n" % workspace,
            encoding="utf-8",
        )
        cls._write_config()
        cls._write_local_validator()

        cls.old_official = os.environ.pop("OKF_VALIDATE_PY", None)
        cls.addClassCleanup(cls._restore_official_env)

        code, stdout, stderr = cls._invoke(
            ["build", "--repo", str(cls.repo), "--json"]
        )
        cls.build_code = code
        cls.build_stdout = stdout
        cls.build_stderr = stderr

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    @classmethod
    def _restore_official_env(cls) -> None:
        if cls.old_official is None:
            os.environ.pop("OKF_VALIDATE_PY", None)
        else:
            os.environ["OKF_VALIDATE_PY"] = cls.old_official

    @classmethod
    def _write_config(cls) -> None:
        (cls.repo / ".docsconfig").write_text(
            "AGENT_ROOT=%s\n"
            "AGENT_DIR=.agents\n"
            "REPO_DIR=%s\n"
            "DOC_DIR=application\n"
            "KNOWLEDGE_TYPE=application\n" % (cls.agent_root, cls.repo.name),
            encoding="utf-8",
        )

    @classmethod
    def _write_local_validator(cls) -> None:
        path = (
            cls.doc_root
            / ".agents"
            / "skills"
            / "docs-okf"
            / "scripts"
            / "okf-validate.sh"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(0o755)

    @classmethod
    def _invoke(cls, argv: list[str]) -> tuple[int, str, str]:
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                code = main(argv)
            except SystemExit as exc:
                status = exc.code
                code = 0 if status is None else status if isinstance(status, int) else 1
        return code, stdout.getvalue(), stderr.getvalue()

    def _json(self, stdout: str) -> dict:
        text = stdout.strip()
        self.assertTrue(text.startswith("{"), text)
        self.assertTrue(text.endswith("}"), text)
        value = json.loads(text)
        self.assertIsInstance(value, dict)
        return value

    def _command_json(self, argv: list[str], expected_code: int = 0) -> dict:
        code, stdout, stderr = self._invoke(argv)
        self.assertEqual(expected_code, code, stdout + stderr)
        return self._json(stdout)

    def test_build_creates_only_fixed_index_and_no_bundle_artifacts(self) -> None:
        self.assertEqual(0, self.build_code, self.build_stdout + self.build_stderr)
        build = self._json(self.build_stdout)
        self.assertTrue(build["ok"])

        index_db = self.doc_root / ".knowledge-index" / "knowledge.sqlite3"
        self.assertTrue(index_db.is_file())
        self.assertEqual(index_db.resolve(), Path(build["index_db"]).resolve())

        for name in FORBIDDEN_BUNDLE_NAMES:
            self.assertEqual([], list(self.doc_root.rglob(name)))
        for name in FORBIDDEN_BUNDLE_FILES:
            self.assertFalse((self.doc_root / name).exists())
        self.assertFalse(any(path.name.endswith(".html") for path in self.doc_root.rglob("*")))
        index_dir = self.doc_root / ".knowledge-index"
        self.assertEqual(
            sorted(path.name for path in index_dir.iterdir()),
            [".gitignore", "knowledge.sqlite3"],
        )
        self.assertEqual("*\n", (index_dir / ".gitignore").read_text(encoding="utf-8"))

    def test_entity_exposes_unverified_identity_and_low_trust(self) -> None:
        payload = self._command_json(
            [
                "entity",
                "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE",
                "--repo",
                str(self.repo),
                "--json",
            ]
        )

        self.assertTrue(payload["found"])
        self.assertEqual("API-EXAMPLE", payload["id"])
        self.assertEqual("APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", payload["full_id"])
        self.assertEqual("UNVERIFIED", payload["identity_status"])
        self.assertEqual("UNVERIFIED", payload["relation_status"])
        self.assertEqual("unverified", payload["official_trust_tier"])
        self.assertEqual("low", payload["trust_label"])
        self.assertLessEqual(payload["trust_score"], 49)

    def test_api_and_table_trust_distinction_from_persisted_evidence(self) -> None:
        index_db = self.doc_root / ".knowledge-index" / "knowledge.sqlite3"
        backup = self.base / "acceptance-index-backup.sqlite3"
        shutil.copy2(index_db, backup)
        self.addCleanup(shutil.copy2, backup, index_db)

        fresh = datetime.now(timezone.utc).isoformat()
        connection = sqlite3.connect(str(index_db))
        try:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(entities)")}
            api_key = connection.execute(
                "SELECT node_key FROM entities WHERE id = ?", ("API-EXAMPLE",)
            ).fetchone()[0]
            table_key = connection.execute(
                "SELECT node_key FROM entities WHERE id = ?", ("TBL-EXAMPLE",)
            ).fetchone()[0]
            for key in (api_key, table_key):
                connection.execute(
                    "UPDATE relations SET status = 'PASS' WHERE source_key = ? OR target_key = ?",
                    (key, key),
                )
            connection.execute(
                "UPDATE entities SET identity_status = 'UNVERIFIED' WHERE node_key = ?",
                (api_key,),
            )
            connection.execute(
                "UPDATE entities SET identity_status = 'PASS' WHERE node_key = ?",
                (table_key,),
            )
            if "timestamp" in columns:
                connection.execute(
                    "UPDATE entities SET timestamp = ? WHERE node_key IN (?, ?)",
                    (fresh, api_key, table_key),
                )
            connection.commit()
        finally:
            connection.close()

        api = self._command_json(
            [
                "entity",
                "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE",
                "--repo",
                str(self.repo),
                "--json",
            ]
        )
        table = self._command_json(
            ["entity", "TBL-EXAMPLE", "--repo", str(self.repo), "--json"]
        )

        self.assertEqual(api["full_id"], "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE")
        self.assertEqual(api["identity_status"], "UNVERIFIED")
        self.assertEqual(api["relation_status"], "PASS")
        self.assertEqual(api["trust_score"], 45)
        self.assertEqual(api["trust_label"], "low")
        self.assertEqual(table["identity_status"], "PASS")
        self.assertEqual(table["relation_status"], "PASS")
        self.assertEqual(table["trust_score"], 75)
        self.assertEqual(table["trust_label"], "medium")

    def test_neighbors_keep_unresolved_external_relations(self) -> None:
        payload = self._command_json(
            [
                "neighbors",
                "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE",
                "--repo",
                str(self.repo),
                "--json",
            ]
        )

        relations = {
            (edge["verb"], edge["target_id"]) for edge in payload["outgoing"]
        }
        self.assertEqual(
            {
                ("implements_to", "APP-EXAMPLE/MS-EXAMPLE"),
                ("supports_to", "FT-EXAMPLE"),
                ("maps_to", "UC-EXAMPLE"),
            },
            relations,
        )
        self.assertTrue(all(edge["status"] == "UNVERIFIED" for edge in payload["outgoing"]))

        nodes = {node["id"]: node for node in payload["nodes"]}
        for target in ("APP-EXAMPLE/MS-EXAMPLE", "FT-EXAMPLE", "UC-EXAMPLE"):
            self.assertIn(target, nodes)
            self.assertEqual("UNVERIFIED", nodes[target]["identity_status"])
            self.assertEqual("", nodes[target]["path"])
            self.assertFalse(nodes[target]["available"])

    def test_search_short_chinese_query_returns_entity_and_chapter(self) -> None:
        payload = self._command_json(
            ["search", "接口", "--repo", str(self.repo), "--json", "--limit", "20"]
        )

        results = payload["results"]
        self.assertTrue(any(result["kind"] == "entity" for result in results))
        self.assertTrue(
            any(
                result["kind"] != "entity"
                and result["type"] == "Architecture Chapter"
                for result in results
            )
        )

    def test_search_entity_hit_joins_graph_identity(self) -> None:
        payload = self._command_json(
            ["search", "API-EXAMPLE", "--repo", str(self.repo), "--json", "--limit", "20"]
        )

        results = payload["results"]
        self.assertTrue(results)
        exact = results[0]
        self.assertEqual("entity", exact["kind"])
        self.assertEqual("application/MS-EXAMPLE/API-EXAMPLE.md", exact["path"])
        self.assertEqual("API-EXAMPLE", exact["id"])
        self.assertEqual("APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", exact["full_id"])
        self.assertTrue(exact["node_key"])

    def test_path_to_external_target_is_one_edge(self) -> None:
        payload = self._command_json(
            [
                "path",
                "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE",
                "APP-EXAMPLE/MS-EXAMPLE",
                "--repo",
                str(self.repo),
                "--json",
            ]
        )

        self.assertTrue(payload["found"])
        self.assertEqual(1, len(payload["edges"]))
        self.assertEqual("APP-EXAMPLE/MS-EXAMPLE", payload["edges"][0]["target_id"])
        self.assertEqual(
            ["APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", "APP-EXAMPLE/MS-EXAMPLE"],
            payload["identities"],
        )

    def test_official_validation_error_fails_and_warning_passes(self) -> None:
        error_validator = self.base / "validator-error.py"
        error_validator.write_text(
            "import json\n"
            "print(json.dumps({'errors': [{'code': 'E999', 'message': 'boom'}], 'warnings': []}))\n"
            "raise SystemExit(0)\n",
            encoding="utf-8",
        )
        error = self._command_json(
            [
                "validate",
                "--repo",
                str(self.repo),
                "--official-validator",
                str(error_validator),
                "--json",
            ],
            expected_code=1,
        )
        self.assertTrue(error["local"]["ok"])
        self.assertFalse(error["official"]["ok"])
        self.assertEqual("FAIL", error["official"]["status"])

        warning_validator = self.base / "validator-warning.py"
        warning_validator.write_text(
            "import json\n"
            "print(json.dumps({'errors': 0, 'warnings': 1, 'codes': ['W125']}))\n"
            "raise SystemExit(0)\n",
            encoding="utf-8",
        )
        warning = self._command_json(
            [
                "validate",
                "--repo",
                str(self.repo),
                "--official-validator",
                str(warning_validator),
                "--json",
            ]
        )
        self.assertTrue(warning["local"]["ok"])
        self.assertTrue(warning["official"]["ok"])
        self.assertEqual("PASS", warning["official"]["status"])
        self.assertEqual(1, warning["official"]["warnings"])


if __name__ == "__main__":
    unittest.main()
