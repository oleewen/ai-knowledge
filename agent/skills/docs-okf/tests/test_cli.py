"""CLI command and JSON contract tests for okf-index."""

from __future__ import annotations

import json
import os
import shlex
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.cli import main  # noqa: E402
from okf_index.trust import TrustScore  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
REAL_AGENT = ROOT / "agent"

_ANSI = "\x1b"


def _invoke(argv: list[str]) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            code = main(argv)
        except SystemExit as exc:
            status = exc.code
            code = 0 if status is None else status if isinstance(status, int) else 1
    return code, stdout.getvalue(), stderr.getvalue()


def _json_object(testcase: unittest.TestCase, stdout: str) -> dict:
    text = stdout.strip()
    testcase.assertNotIn(_ANSI, stdout)
    testcase.assertTrue(text.startswith("{"))
    testcase.assertTrue(text.endswith("}"))
    payload = json.loads(text)
    testcase.assertIsInstance(payload, dict)
    return payload


def _entity_text(
    eid: str,
    hierarchy: str,
    type_name: str,
    title: str,
    relations: str,
    details: str,
) -> str:
    return (
        "---\n"
        "type: %s\n"
        "title: %s\n"
        "description: Test entity\n"
        "tags: [application, %s]\n"
        'timestamp: "2026-11-07T00:00:00+08:00"\n'
        "id: %s\n"
        "perspective: application\n"
        "hierarchy: %s\n"
        "layer_scope: application\n"
        "---\n"
        "<!-- markdownlint-disable-next-line MD025 -->\n"
        "# %s\n\n"
        "## 关系\n"
        "%s\n"
        "## 跨视角\n"
        "\n"
        "## 详细说明\n"
        "%s\n"
    ) % (type_name, title, hierarchy, eid, hierarchy, title, relations.rstrip(), details.rstrip())


def _write_docsconfig(repo: Path, agent_root: Path, workspace: Path) -> None:
    (repo / ".docsconfig").write_text(
        "AGENT_ROOT=%s\n"
        "AGENT_DIR=agents\n"
        "REPO_DIR=%s\n"
        "DOC_DIR=docs\n"
        "KNOWLEDGE_TYPE=application\n" % (agent_root, repo.name),
        encoding="utf-8",
    )
    configs = agent_root / "agents" / "configs"
    configs.parent.mkdir(parents=True, exist_ok=True)
    configs.write_text("WORK_SPACE=%s\n" % workspace, encoding="utf-8")


def _link_agent_tree(agent_root: Path) -> None:
    agent_dir = agent_root / "agents"
    agent_dir.mkdir(parents=True, exist_ok=True)
    for name in ("skills", "scripts"):
        link = agent_dir / name
        if not link.exists():
            link.symlink_to(REAL_AGENT / name)


def _init_query_repo(base: Path) -> Path:
    workspace = base / "ws"
    repo = workspace / "cli-repo"
    doc_root = repo / "docs"
    doc_root.mkdir(parents=True)
    agent_root = base / "agent-root"
    _link_agent_tree(agent_root)
    _write_docsconfig(repo, agent_root, workspace)
    (doc_root / "README.md").write_text("# README\n", encoding="utf-8")
    knowledge = doc_root / "knowledge" / "application" / "MS-EXAMPLE"
    knowledge.mkdir(parents=True)
    (knowledge / "API-EXAMPLE.md").write_text(
        _entity_text(
            "API-EXAMPLE",
            "API",
            "API Endpoint",
            "示例接口",
            "- implements_to: MS-EXAMPLE",
            "创建接口资源。接口全文标记 " + ("内容 " * 80),
        ),
        encoding="utf-8",
    )
    (knowledge / "MS-EXAMPLE.md").write_text(
        _entity_text(
            "MS-EXAMPLE",
            "MS",
            "Microservice",
            "示例微服务",
            "- implemented_by: API-EXAMPLE",
            "微服务说明。",
        ),
        encoding="utf-8",
    )
    guides = doc_root / "knowledge" / "guides"
    guides.mkdir()
    for index in range(12):
        (guides / ("g%02d.md" % index)).write_text(
            "---\n"
            "type: Guide\n"
            "title: 接口指南 %02d\n"
            "description: 接口说明\n"
            "tags: [guide]\n"
            "---\n"
            "# 接口指南 %02d\n" % (index, index),
            encoding="utf-8",
        )
    return repo


class CliParserTests(unittest.TestCase):
    def test_help_exits_0(self) -> None:
        code, stdout, stderr = _invoke(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("okf-index", stdout + stderr)
        self.assertNotIn(_ANSI, stdout + stderr)

    def test_unknown_command_exits_2(self) -> None:
        code, _stdout, _stderr = _invoke(["not-a-command"])
        self.assertEqual(code, 2)

    def test_knowledge_option_replaces_docs_dir(self) -> None:
        code, stdout, stderr = _invoke(["build", "--help"])
        self.assertEqual(code, 0)
        text = stdout + stderr
        self.assertIn("--knowledge", text)
        self.assertNotIn("--docs-dir", text)
        self.assertNotIn("--doc-dir", text)
        self.assertNotIn("--layer", text)

    def test_direction_default_is_documented_as_both(self) -> None:
        code, stdout, stderr = _invoke(["neighbors", "--help"])
        self.assertEqual(code, 0)
        text = stdout + stderr
        self.assertIn("both", text)
        self.assertIn("默认", text)

    def test_depth_out_of_range_exits_2(self) -> None:
        code, _stdout, _stderr = _invoke(["neighbors", "API-EXAMPLE", "--depth", "4"])
        self.assertEqual(code, 2)


class CliBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="okf-index-cli-build-")
        self.addCleanup(self._tmp.cleanup)
        self.repo = _init_query_repo(Path(self._tmp.name))
        self.doc_root = self.repo / "docs"

    def test_build_json_is_stable_and_creates_only_knowledge_index(self) -> None:
        before = {path.relative_to(self.repo).as_posix() for path in self.repo.rglob("*")}
        code, stdout, _stderr = _invoke(["build", "--repo", str(self.repo), "--json"])
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        for key in ("command", "ok", "index_db", "documents", "concepts", "entities", "edges", "warnings"):
            self.assertIn(key, payload)
        self.assertEqual(payload["command"], "build")
        self.assertTrue(payload["ok"])
        self.assertTrue(str(payload["index_db"]).endswith(".knowledge-index/knowledge.sqlite3"))
        self.assertGreater(payload["documents"], 0)
        self.assertGreater(payload["entities"], 0)
        self.assertGreater(payload["edges"], 0)
        self.assertIsInstance(payload["warnings"], list)

        index_dir = self.doc_root / ".knowledge-index"
        self.assertTrue((index_dir / "knowledge.sqlite3").is_file())
        self.assertEqual((index_dir / ".gitignore").read_text(encoding="utf-8"), "*\n")
        self.assertEqual(
            {path.name for path in index_dir.iterdir()},
            {".gitignore", "knowledge.sqlite3"},
        )
        for banned in ("index.md", "viz.html", "log.md"):
            self.assertFalse((self.doc_root / banned).exists())
            self.assertFalse((self.repo / banned).exists())
        after = {path.relative_to(self.repo).as_posix() for path in self.repo.rglob("*") if not path.is_symlink()}
        created = {path for path in after - before if not path.endswith("/configs")}
        self.assertTrue(created)
        self.assertTrue(all(".knowledge-index/" in path or path.endswith(".knowledge-index") for path in created))

        con = sqlite3.connect(str(index_dir / "knowledge.sqlite3"))
        try:
            verbs = {row[0] for row in con.execute("SELECT verb FROM relations")}
            ids = {row[0] for row in con.execute("SELECT id FROM entities")}
        finally:
            con.close()
        self.assertIn("implements_to", verbs)
        self.assertIn("implemented_by", verbs)
        self.assertIn("API-EXAMPLE", ids)
        self.assertIn("MS-EXAMPLE", ids)


class CliQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="okf-index-cli-query-")
        cls.repo = _init_query_repo(Path(cls._tmp.name))
        code, stdout, stderr = _invoke(["build", "--repo", str(cls.repo), "--json"])
        if code != 0:
            raise AssertionError("fixture build failed (%s): %s\n%s" % (code, stdout, stderr))
        cls.build = json.loads(stdout)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _args(self, *argv: str) -> list[str]:
        return [*argv, "--repo", str(self.repo)]

    def test_search_json_contract_and_default_limit(self) -> None:
        code, stdout, _stderr = _invoke(self._args("search", "接口", "--json"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(payload["query"], "接口")
        self.assertIn("kind", payload)
        self.assertIsInstance(payload["kind"], str)
        self.assertIsInstance(payload["results"], list)
        self.assertEqual(len(payload["results"]), 10)
        self.assertTrue(
            any(item.get("id") == "API-EXAMPLE" or "API-EXAMPLE" in str(item.get("path")) for item in payload["results"])
            or any("接口" in str(item.get("title") or "") or "接口" in str(item.get("snippet") or "") for item in payload["results"])
        )
        for item in payload["results"]:
            self.assertLessEqual(len(item.get("snippet") or ""), 160)

        limited, limited_out, _err = _invoke(self._args("search", "接口", "--json", "--limit", "2"))
        self.assertEqual(limited, 0, limited_out)
        self.assertEqual(len(_json_object(self, limited_out)["results"]), 2)

    def test_search_text_is_one_result_per_line(self) -> None:
        code, stdout, _stderr = _invoke(self._args("search", "接口", "--limit", "3"))
        self.assertEqual(code, 0, stdout)
        self.assertNotIn(_ANSI, stdout)
        self.assertFalse(stdout.lstrip().startswith("{"))
        lines = [line for line in stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(line.count("\t") >= 4 for line in lines))

    def test_search_full_keeps_long_snippet(self) -> None:
        code, stdout, _stderr = _invoke(self._args("search", "接口全文标记", "--json", "--full"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(len(payload["results"]), 1)
        self.assertGreater(len(payload["results"][0]["snippet"]), 160)

    def test_entity_json_includes_trust(self) -> None:
        code, stdout, _stderr = _invoke(self._args("entity", "API-EXAMPLE", "--json"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        for key in (
            "node_key",
            "id",
            "full_id",
            "path",
            "identity_status",
            "trust_score",
            "official_trust_tier",
            "trust_label",
        ):
            self.assertIn(key, payload)
        self.assertEqual(payload["id"], "API-EXAMPLE")
        self.assertIn("API-EXAMPLE.md", payload["path"])
        self.assertIsInstance(payload["trust_score"], int)
        self.assertNotIsInstance(payload["trust_score"], bool)
        self.assertEqual(payload["official_trust_tier"], "unverified")
        self.assertTrue(payload["trust_label"])

    def test_entity_trust_receives_persisted_timestamp_and_conservative_evidence(self) -> None:
        trust = TrustScore(
            score=15,
            label="low",
            basis={},
            formula="ai-knowledge/trust-v2",
            official_trust_tier="unverified",
        )
        with mock.patch("okf_index.cli.score_entity", return_value=trust) as score:
            code, stdout, stderr = _invoke(self._args("entity", "API-EXAMPLE", "--json"))

        self.assertEqual(code, 0, stdout + stderr)
        args = score.call_args.args
        self.assertEqual(args[0], "UNVERIFIED")
        self.assertEqual(args[1], "UNVERIFIED")
        self.assertEqual(args[2], "NOT_RUN")
        self.assertEqual(args[3], "2026-11-07T00:00:00+08:00")
        self.assertEqual(args[4], "unverified")

    def test_entity_text_is_one_line(self) -> None:
        code, stdout, _stderr = _invoke(self._args("entity", "API-EXAMPLE"))
        self.assertEqual(code, 0, stdout)
        lines = [line for line in stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1)
        self.assertIn("API-EXAMPLE", lines[0])
        self.assertNotIn(_ANSI, stdout)

    def test_missing_entity_is_not_pass(self) -> None:
        code, stdout, _stderr = _invoke(self._args("entity", "MISSING-EXAMPLE", "--json"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(payload["status"], "not_found")
        self.assertNotEqual(payload.get("official_trust_tier"), "PASS")
        self.assertNotEqual(payload.get("identity_status"), "PASS")

    def test_neighbors_both_includes_outgoing_and_incoming(self) -> None:
        code, stdout, _stderr = _invoke(
            self._args("neighbors", "API-EXAMPLE", "--depth", "1", "--direction", "both", "--json")
        )
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(payload["direction"], "both")
        self.assertEqual(payload["depth"], 1)
        self.assertTrue(payload["outgoing"])
        self.assertTrue(payload["incoming"])
        self.assertTrue(any(edge.get("target_id") == "MS-EXAMPLE" or edge.get("verb") == "implements_to" for edge in payload["outgoing"]))
        self.assertTrue(any(edge.get("verb") == "implemented_by" or edge.get("source_id") or edge.get("target_id") == "API-EXAMPLE" for edge in payload["incoming"]))

    def test_neighbors_default_direction_is_both(self) -> None:
        code, stdout, _stderr = _invoke(self._args("neighbors", "API-EXAMPLE", "--json"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(payload["direction"], "both")
        self.assertTrue(payload["outgoing"])
        self.assertTrue(payload["incoming"])

    def test_path_json_found_and_not_found(self) -> None:
        code, stdout, _stderr = _invoke(self._args("path", "API-EXAMPLE", "MS-EXAMPLE", "--json"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertTrue(payload["found"])
        self.assertGreaterEqual(len(payload["path"]), 2)
        self.assertIn("API-EXAMPLE", payload["identities"])
        self.assertIn("MS-EXAMPLE", payload["identities"])

        missing_code, missing_out, _err = _invoke(self._args("path", "API-EXAMPLE", "MISSING-EXAMPLE", "--json"))
        self.assertEqual(missing_code, 0, missing_out)
        missing = _json_object(self, missing_out)
        self.assertFalse(missing["found"])
        self.assertEqual(missing["status"], "not_found")

    def test_stats_json_counts(self) -> None:
        code, stdout, _stderr = _invoke(self._args("stats", "--json"))
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        for key in ("documents", "concepts", "entities", "edges"):
            self.assertIn(key, payload)
            self.assertIsInstance(payload[key], int)
            self.assertGreater(payload[key], 0)
        markdown = [path for path in self.doc_paths() if path.suffix == ".md"]
        self.assertEqual(payload["documents"], len(markdown))
        self.assertEqual(payload["concepts"], len(markdown))
        self.assertGreaterEqual(payload["entities"], 2)
        self.assertGreaterEqual(payload["edges"], 2)
        self.assertEqual(payload["documents"], self.build["documents"])
        self.assertEqual(payload["edges"], self.build["edges"])

    def doc_paths(self) -> list[Path]:
        return [path for path in (self.repo / "docs" / "knowledge").rglob("*.md") if ".knowledge-index" not in path.parts]


class CliValidateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="okf-index-cli-validate-")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.workspace = self.base / "ws"
        self.repo = self.workspace / "cli-repo"
        self.doc_root = self.repo / "docs"
        self.doc_root.mkdir(parents=True)
        self.agent_root = self.base / "agent-root"
        (self.agent_root / "agents").mkdir(parents=True)
        _write_docsconfig(self.repo, self.agent_root, self.workspace)
        (self.doc_root / "README.md").write_text("# README\n", encoding="utf-8")
        (self.doc_root / "knowledge").mkdir()
        self._old_official = os.environ.pop("OKF_VALIDATE_PY", None)
        self.addCleanup(self._restore_official_env)

    def _restore_official_env(self) -> None:
        if self._old_official is None:
            os.environ.pop("OKF_VALIDATE_PY", None)
        else:
            os.environ["OKF_VALIDATE_PY"] = self._old_official

    def _local_script(self) -> Path:
        return (
            self.doc_root
            / "agents"
            / "skills"
            / "docs-okf"
            / "scripts"
            / "okf-validate.sh"
        )

    def _write_local(self, exit_code: int) -> None:
        path = self._local_script()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/usr/bin/env bash\nexit %d\n" % exit_code, encoding="utf-8")
        path.chmod(0o755)

    def _write_validator(self, payload: dict, exit_code: int) -> Path:
        path = self.base / "official_validate.py"
        path.write_text(
            "import json\nprint(json.dumps(%r))\nraise SystemExit(%d)\n" % (payload, exit_code),
            encoding="utf-8",
        )
        return path

    def test_validate_forwards_consumer_root_to_local(self) -> None:
        args_file = self.base / "consumer-args.txt"
        local = self._local_script()
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text(
            "#!/bin/sh\n"
            "printf '%%s\n' \"$@\" > %s\n"
            "exit 0\n" % shlex.quote(str(args_file)),
            encoding="utf-8",
        )
        local.chmod(0o755)
        validator = self._write_validator({"errors": [], "warnings": []}, 0)
        code, stdout, _stderr = _invoke([
            "validate",
            "--repo", str(self.repo),
            "--consumer-root", "consumer-a",
            "--official-validator", str(validator),
            "--json",
        ])
        self.assertEqual(code, 0, stdout)
        self.assertEqual(
            args_file.read_text(encoding="utf-8").splitlines(),
            ["--knowledge", "docs/knowledge", "--consumer-root", "consumer-a"],
        )

    def test_validate_official_error_exits_1_even_if_process_exits_0(self) -> None:
        self._write_local(0)
        validator = self._write_validator({"errors": ["boom"], "warnings": []}, 0)
        code, stdout, _stderr = _invoke([
            "validate",
            "--repo",
            str(self.repo),
            "--official-validator",
            str(validator),
            "--json",
        ])
        self.assertEqual(code, 1, stdout)
        payload = _json_object(self, stdout)
        self.assertFalse(payload["official"]["ok"])
        self.assertEqual(payload["official"]["status"], "FAIL")
        self.assertEqual(payload["official"]["exit_code"], 0)

    def test_validate_ignores_nonzero_exit_when_official_ok(self) -> None:
        self._write_local(0)
        validator = self._write_validator({"errors": [], "warnings": []}, 1)
        code, stdout, _stderr = _invoke([
            "validate",
            "--repo",
            str(self.repo),
            "--official-validator",
            str(validator),
            "--json",
        ])
        self.assertEqual(code, 0, stdout)
        payload = _json_object(self, stdout)
        self.assertTrue(payload["official"]["ok"])
        self.assertEqual(payload["official"]["status"], "PASS")

    def test_validate_missing_official_exits_2(self) -> None:
        self._write_local(0)
        code, stdout, _stderr = _invoke(["validate", "--repo", str(self.repo), "--json"])
        self.assertEqual(code, 2, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(payload["official"]["status"], "NOT_RUN")
        self.assertFalse(payload["official"]["ok"])

    def test_validate_local_failure_exits_1(self) -> None:
        self._write_local(4)
        code, stdout, _stderr = _invoke(["validate", "--repo", str(self.repo), "--json"])
        self.assertEqual(code, 1, stdout)
        payload = _json_object(self, stdout)
        self.assertEqual(payload["official"]["status"], "NOT_RUN")
        self.assertFalse(payload["local"]["ok"])


if __name__ == "__main__":
    unittest.main()
