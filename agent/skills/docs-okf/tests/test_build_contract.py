"""End-to-end tests for the docs-okf build contract wrapper."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from path_helpers import find_bash5, real_agent

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
BUILD_WRAPPER = SCRIPTS / "okf-build.sh"
ENTITY_BEGIN = "<!-- docs-build:entity-index:begin -->"
ENTITY_END = "<!-- docs-build:entity-index:end -->"


def _entity_text(entity_id: str, hierarchy: str, type_name: str) -> str:
    return (
        "---\n"
        "type: %s\n"
        "title: 示例%s\n"
        "description: 示例实体\n"
        "tags: [application]\n"
        'timestamp: "2026-12-01T00:00:00+08:00"\n'
        "id: %s\n"
        "perspective: application\n"
        "hierarchy: %s\n"
        "layer_scope: application\n"
        "---\n"
        "<!-- markdownlint-disable-next-line MD025 -->\n"
        "# 示例%s\n\n"
        "## 关系\n\n- (none)\n\n"
        "## 跨视角\n\n- (none)\n\n"
        "## 详细说明\n\n示例。\n"
    ) % (type_name, hierarchy, entity_id, hierarchy, hierarchy)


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
            link.symlink_to(real_agent() / name)


def _index_guide(entity_lines: list[str] | None = None) -> str:
    lines = entity_lines if entity_lines is not None else ["- [应用](knowledge/application/README.md)"]
    return (
        "# 测试 INDEX-GUIDE\n\n"
        "## 三、知识视角\n\n"
        "### 3.2 实体导航\n\n"
        f"{ENTITY_BEGIN}\n"
        "> 本块由 docs-build 写入。\n\n"
        + "\n".join(lines)
        + "\n"
        f"{ENTITY_END}\n\n"
        "## 六、索引边界\n\n"
        "### 6.1 覆盖范围\n\n候选统计不等于全文精读。\n\n"
        "### 6.3 维护规则\n\n目录变化后更新本指南。\n"
    )


def _ledger(ids: list[str]) -> str:
    rows = "\n".join(
        "| L5 | API | %s | 示例接口 | [%s.md](%s.md) |" % (entity_id, entity_id, entity_id)
        for entity_id in ids
    )
    return (
        "# 应用视角\n\n"
        "## 实体\n\n"
        "### 聚合关系\n\n"
        "| 聚合 | 职责 | 关键落点 |\n"
        "| --- | --- | --- |\n"
        "| API | 接口聚合 | 关键落点不是实体 |\n\n"
        "### 台账\n\n"
        "| 链序 | 层级 | ID | 名称 | 文件/目录 |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"{rows}\n"
    )


def _agents() -> str:
    return (
        "# 测试 AI Agent 指南\n\n"
        "## 核心契约\n\n"
        "### 工作约定\n\n"
        "- **先读后写**：先读入口。\n"
        "- **OKF RAG**：按索引下钻。\n"
        "- **会话结束**：记录未闭合事项。\n\n"
        "### 禁止事项\n\n"
        "- 禁止未确认提交。\n"
    )


class BuildContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="docs-okf-build-contract-")
        self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name).resolve()
        self.repo = self.workspace / "repo"
        self.doc_root = self.repo / "docs"
        self.knowledge = self.doc_root / "knowledge/application"
        self.agent_root = self.workspace / "agent-root"
        self.knowledge.mkdir(parents=True)
        _link_agent_tree(self.agent_root)
        _write_docsconfig(self.repo, self.agent_root, self.workspace)
        (self.knowledge / "API-EXAMPLE.md").write_text(
            _entity_text("API-EXAMPLE", "API", "API Endpoint"), encoding="utf-8"
        )
        (self.knowledge / "README.md").write_text(
            _ledger(["API-EXAMPLE"]), encoding="utf-8"
        )
        (self.doc_root / "INDEX-GUIDE.md").write_text(_index_guide(), encoding="utf-8")
        (self.repo / "AGENTS.md").write_text(_agents(), encoding="utf-8")
        self.bash = find_bash5()

    def run_build(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(self.bash), str(BUILD_WRAPPER), "--repo", str(self.repo), *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def payload(self, result: subprocess.CompletedProcess[str]) -> dict:
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_internal_index_build_keeps_external_contracts_unchanged(self) -> None:
        guide_before = (self.doc_root / "INDEX-GUIDE.md").read_text(encoding="utf-8")
        agents_before = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "okf-index"), "build", "--repo", str(self.repo), "--json"],
            cwd=self.repo,
            text=True,
            capture_output=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual(guide_before, (self.doc_root / "INDEX-GUIDE.md").read_text(encoding="utf-8"))
        self.assertEqual(agents_before, (self.repo / "AGENTS.md").read_text(encoding="utf-8"))

    def test_build_writes_index_guide_status_and_agents_rule(self) -> None:
        data = self.payload(self.run_build("--json"))

        self.assertTrue(data["ok"])
        self.assertEqual("PASS", data["contract"]["index_guide"]["status"])
        self.assertEqual("PASS", data["contract"]["ledger"]["status"])
        self.assertEqual("PASS", data["contract"]["agents"]["status"])
        guide = (self.doc_root / "INDEX-GUIDE.md").read_text(encoding="utf-8")
        self.assertIn("<!-- okf:begin -->", guide)
        self.assertIn("<!-- okf:end -->", guide)
        self.assertIn("| 佐证状态 | `PASS` |", guide)
        self.assertLess(guide.index("## 六、索引边界"), guide.index("<!-- okf:begin -->"))
        agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("<!-- docs-okf:agents:begin -->", agents)
        self.assertIn("OKF 派生索引优先", agents)
        self.assertIn("事实必须回读 Markdown", agents)
        self.assertTrue((self.doc_root / ".knowledge-index/knowledge.sqlite3").is_file())

    def test_build_is_idempotent_for_both_contract_blocks(self) -> None:
        self.payload(self.run_build("--json"))
        self.payload(self.run_build("--json"))

        guide = (self.doc_root / "INDEX-GUIDE.md").read_text(encoding="utf-8")
        agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(1, guide.count("<!-- okf:begin -->"))
        self.assertEqual(1, guide.count("<!-- okf:end -->"))
        self.assertEqual(1, agents.count("<!-- docs-okf:agents:begin -->"))
        self.assertEqual(1, agents.count("<!-- docs-okf:agents:end -->"))

    def test_ledger_mismatch_warns_without_failing_build(self) -> None:
        (self.knowledge / "README.md").write_text(
            _ledger(["API-EXAMPLE", "GHOST-EXAMPLE"]), encoding="utf-8"
        )
        data = self.payload(self.run_build("--json"))

        self.assertEqual("WARN", data["contract"]["ledger"]["status"])
        self.assertIn("GHOST-EXAMPLE", data["contract"]["ledger"]["missing"])
        guide = (self.doc_root / "INDEX-GUIDE.md").read_text(encoding="utf-8")
        self.assertIn("| 佐证状态 | `WARN` |", guide)

    def test_missing_index_guide_is_a_hard_error(self) -> None:
        (self.doc_root / "INDEX-GUIDE.md").unlink()
        result = self.run_build("--json")

        self.assertNotEqual(0, result.returncode)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertIn("INDEX-GUIDE", payload["error"])
        self.assertNotIn("docs-okf:agents:begin", (self.repo / "AGENTS.md").read_text(encoding="utf-8"))

    def test_missing_index_boundary_section_is_a_hard_error(self) -> None:
        guide = _index_guide().replace("## 六、索引边界", "## 六、其他")
        (self.doc_root / "INDEX-GUIDE.md").write_text(guide, encoding="utf-8")
        result = self.run_build("--json")

        self.assertNotEqual(0, result.returncode)
        payload = json.loads(result.stdout)
        self.assertIn("索引边界", payload["error"])

    def test_missing_entity_navigation_is_a_hard_error(self) -> None:
        guide = _index_guide().replace(ENTITY_BEGIN, "<!-- removed -->").replace(
            ENTITY_END, "<!-- removed -->"
        ).replace("### 3.2 实体导航", "### 实体导航")
        (self.doc_root / "INDEX-GUIDE.md").write_text(guide, encoding="utf-8")
        result = self.run_build("--json")

        self.assertNotEqual(0, result.returncode)
        payload = json.loads(result.stdout)
        self.assertIn("实体导航", payload["error"])

    def test_missing_agents_warns_but_still_builds(self) -> None:
        (self.repo / "AGENTS.md").unlink()
        data = self.payload(self.run_build("--json"))

        self.assertEqual("WARN", data["contract"]["agents"]["status"])
        self.assertFalse((self.repo / "AGENTS.md").exists())
        guide = (self.doc_root / "INDEX-GUIDE.md").read_text(encoding="utf-8")
        self.assertIn("<!-- okf:begin -->", guide)

    def test_malformed_agents_marker_warns_without_overwrite(self) -> None:
        original = _agents() + "\n<!-- docs-okf:agents:begin -->\npartial\n"
        (self.repo / "AGENTS.md").write_text(original, encoding="utf-8")
        data = self.payload(self.run_build("--json"))

        self.assertEqual("WARN", data["contract"]["agents"]["status"])
        self.assertEqual(original, (self.repo / "AGENTS.md").read_text(encoding="utf-8"))

    def test_agents_without_marker_inserts_under_work_conventions(self) -> None:
        self.payload(self.run_build("--json"))
        agents = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        begin = agents.index("<!-- docs-okf:agents:begin -->")
        forbidden = agents.index("### 禁止事项")

        self.assertLess(agents.index("OKF RAG"), begin)
        self.assertLess(begin, agents.index("会话结束"))
        self.assertLess(begin, forbidden)


if __name__ == "__main__":
    unittest.main()
