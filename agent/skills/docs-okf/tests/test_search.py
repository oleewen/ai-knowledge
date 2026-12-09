"""Search, ranking and snippet tests for okf-index."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.config import IndexConfig  # noqa: E402
from okf_index.db import build_index  # noqa: E402
from okf_index.query import SearchHit, search  # noqa: E402
from okf_index.scan import scan_documents  # noqa: E402


ENTITY_META = {
    "type": "API Endpoint",
    "title": "示例接口",
    "description": "接口端点。",
    "tags": ["application", "API"],
    "timestamp": "2026-12-05T00:00:00+08:00",
    "id": "API-EXAMPLE",
    "perspective": "application",
    "hierarchy": "API",
    "layer_scope": "application",
}


def _frontmatter(meta: dict, body: str) -> str:
    block = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    return "---\n%s---\n%s" % (block, body)


def _entity(
    path: str,
    body: str,
    *,
    id_: str = "API-EXAMPLE",
    title: str = "示例接口",
    description: str = "接口端点。",
    tags: list[str] | None = None,
) -> str:
    meta = dict(ENTITY_META)
    meta.update(
        {
            "id": id_,
            "title": title,
            "description": description,
            "tags": list(tags if tags is not None else ["application", "API"]),
        }
    )
    if not path.startswith("knowledge/"):
        path = "knowledge/application/MS-EXAMPLE/%s" % path
    return _frontmatter(meta, body)


def _concept(
    title: str,
    body: str,
    *,
    description: str = "",
    type_: str = "Guide",
    tags: list[str] | None = None,
) -> str:
    meta = {
        "type": type_,
        "title": title,
        "description": description,
        "tags": list(tags or []),
    }
    return _frontmatter(meta, body)


class _EmptyCursor:
    def fetchall(self) -> list:
        return []


class _RecordingConnection:
    def __init__(self) -> None:
        self.executions: list[tuple[str, tuple]] = []
        self.row_factory = None

    def execute(self, sql: str, params: tuple = ()) -> _EmptyCursor:
        self.executions.append((sql, tuple(params)))
        return _EmptyCursor()

    def close(self) -> None:
        return None


class SearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.doc_root = self.tmp / "application"
        self.doc_root.mkdir()
        self.config = IndexConfig(
            repo=self.tmp,
            doc_root=self.doc_root,
            knowledge_root=self.doc_root,
            layer="application",
            knowledge_type="application",
            agent_tree=self.tmp / ".agents",
            index_dir=self.doc_root / ".knowledge-index",
            index_db=self.doc_root / ".knowledge-index" / "knowledge.sqlite3",
            config_path=self.tmp / ".docsconfig",
        )

    def _write(self, relative_path: str, content: str) -> None:
        path = self.doc_root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def _build(self, documents: list[tuple[str, str]]) -> None:
        for relative_path, content in documents:
            self._write(relative_path, content)
        build_index(self.config, scan_documents(self.config))

    def _by_path(self, hits: list[SearchHit]) -> dict[str, SearchHit]:
        return {hit.path: hit for hit in hits}

    def test_multi_token_english_short_terms_match_body_phrase(self) -> None:
        self._build([("short-tokens.md", "AB CD appears here.\n")])

        self.assertEqual(search(self.config, "AB CD")[0].path, "short-tokens.md")

    def test_multi_token_chinese_short_terms_match_body_phrase(self) -> None:
        self._build([("chinese-short-tokens.md", "接口 说明 正文\n")])

        self.assertEqual(search(self.config, "接口 说明")[0].path, "chinese-short-tokens.md")

    def test_multi_token_chinese_short_terms_match_contiguous_body(self) -> None:
        self._build(
            [
                ("data-model.md", "数据结构说明\n"),
                ("algorithm.md", "算法设计说明\n"),
            ]
        )

        self.assertEqual(search(self.config, "数据 结构")[0].path, "data-model.md")
        self.assertEqual(search(self.config, "算法 设计")[0].path, "algorithm.md")

    def test_exact_id_ranks_before_body_only_match(self) -> None:
        entity_path = "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md"
        self._build(
            [
                (entity_path, _entity("API-EXAMPLE.md", "# 示例接口\n创建资源。\n")),
                ("body.md", "The API-EXAMPLE token appears only in this body.\n"),
            ]
        )

        hits = search(self.config, "API-EXAMPLE")

        self.assertEqual([hit.path for hit in hits], [entity_path, "body.md"])
        self.assertGreater(hits[0].score, hits[1].score)

    def test_exact_title_ranks_before_title_prefix(self) -> None:
        self._build(
            [
                ("exact.md", _concept("Payment Flow", "Exactly titled chapter.\n")),
                ("prefix.md", _concept("Payment Flow Advanced", "Prefix chapter.\n")),
            ]
        )

        hits = search(self.config, "Payment Flow")
        by_path = self._by_path(hits)

        self.assertGreater(by_path["exact.md"].score, by_path["prefix.md"].score)
        self.assertLess(hits.index(by_path["exact.md"]), hits.index(by_path["prefix.md"]))

    def test_tag_match_ranks_before_body_only_match(self) -> None:
        self._build(
            [
                ("tagged.md", _concept("Billing Guide", "No query in this body.\n", tags=["billing"])),
                ("body.md", "A body-only billing mention.\n"),
            ]
        )

        hits = search(self.config, "billing")
        by_path = self._by_path(hits)

        self.assertIn("tagged.md", by_path)
        self.assertIn("body.md", by_path)
        self.assertGreater(by_path["tagged.md"].score, by_path["body.md"].score)

    def test_two_character_chinese_interface_returns_entity_and_chapter(self) -> None:
        entity_path = "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md"
        self._build(
            [
                (
                    entity_path,
                    _entity(
                        "API-EXAMPLE.md",
                        "# 接口说明\n这里是接口正文。\n",
                        title="创建接口",
                        description="接口描述。",
                    ),
                ),
                ("chapters/interface.md", _concept("接口章节", "章节正文也包含接口。\n")),
            ]
        )

        hits = search(self.config, "接口")
        by_path = self._by_path(hits)

        self.assertIn(entity_path, by_path)
        self.assertIn("chapters/interface.md", by_path)
        self.assertEqual(by_path[entity_path].kind, "entity")
        self.assertEqual(by_path["chapters/interface.md"].kind, "doc-concept")

    def test_two_character_chinese_order_returns_matching_document(self) -> None:
        self._build([("orders.md", "订单创建与取消流程。\n")])

        hits = search(self.config, "订单")

        self.assertEqual([hit.path for hit in hits], ["orders.md"])
        self.assertIn("订单", hits[0].snippet)

    def test_limit_truncates_sorted_results(self) -> None:
        self._build(
            [
                ("a.md", "limitneedle a\n"),
                ("b.md", "limitneedle b\n"),
                ("c.md", "limitneedle c\n"),
            ]
        )

        self.assertEqual(len(search(self.config, "limitneedle", limit=2)), 2)
        self.assertEqual(search(self.config, "limitneedle", limit=0), [])

    def test_full_returns_body_while_default_snippet_is_bounded(self) -> None:
        body = "Intro\ncontract " + ("x" * 240) + "\n"
        self._build([("long.md", body)])

        compact = search(self.config, "contract")[0]
        full = search(self.config, "contract", full=True)[0]

        self.assertLessEqual(len(compact.snippet), 160)
        self.assertTrue(compact.snippet.endswith("..."))
        self.assertEqual(full.snippet, body)

    def test_snippet_uses_first_matching_line_and_strips_markdown(self) -> None:
        body = "Intro\n## `search_query` and **bold**\nLater search_query line.\n"
        self._build([("markdown.md", body)])

        hit = search(self.config, "search_query")[0]

        self.assertEqual(hit.snippet, "search_query and bold")

    def test_snippet_preserves_literal_asterisk(self) -> None:
        self._build([("math.md", "Math literal 2*3 stays visible.\n")])

        hit = search(self.config, "2*3")[0]

        self.assertEqual(hit.snippet, "Math literal 2*3 stays visible.")

    def test_non_entity_has_no_node_key_or_trust_score(self) -> None:
        self._build([("README.md", "ordinary body\n")])

        hit = search(self.config, "ordinary")[0]

        self.assertIsNone(hit.node_key)
        self.assertIsNone(hit.id)
        self.assertIsNone(hit.full_id)
        self.assertFalse(hasattr(hit, "trust_score"))

    def test_three_or_more_characters_use_fts_match_parameter(self) -> None:
        self._build([("README.md", "ordinary body\n")])
        connection = _RecordingConnection()

        with mock.patch("okf_index.query.sqlite3.connect", return_value=connection):
            self.assertEqual(search(self.config, "ordinary"), [])

        sql = " ".join(statement for statement, _params in connection.executions)
        params = [value for _statement, values in connection.executions for value in values]
        self.assertIn("documents_fts MATCH ?", sql)
        self.assertIn("ordinary", params)
        self.assertNotIn("ordinary", sql)

    def test_one_or_two_characters_use_parameterized_like_fallback(self) -> None:
        self._build([("README.md", "接口正文\n")])
        connection = _RecordingConnection()

        with mock.patch("okf_index.query.sqlite3.connect", return_value=connection):
            self.assertEqual(search(self.config, "接口"), [])

        sql = " ".join(statement for statement, _params in connection.executions)
        params = [value for _statement, values in connection.executions for value in values]
        self.assertIn("LIKE '%' || ? || '%'", sql)
        self.assertNotIn("MATCH", sql.upper())
        self.assertIn("接口", params)
        self.assertNotIn("接口", sql)

    def test_any_short_token_uses_parameterized_like_fallback(self) -> None:
        self._build([("README.md", "数据结构说明\n")])
        connection = _RecordingConnection()

        with mock.patch("okf_index.query.sqlite3.connect", return_value=connection):
            self.assertEqual(search(self.config, "数据 结构"), [])

        sql = " ".join(statement for statement, _params in connection.executions)
        params = [value for _statement, values in connection.executions for value in values]
        self.assertIn("LIKE '%' || ? || '%'", sql)
        self.assertNotIn("MATCH", sql.upper())
        self.assertIn("数据", params)
        self.assertIn("结构", params)
        self.assertNotIn("数据", sql)
        self.assertNotIn("结构", sql)

    def test_one_character_uses_parameterized_like_fallback(self) -> None:
        self._build([("one.md", "单字正文\n")])
        connection = _RecordingConnection()

        with mock.patch("okf_index.query.sqlite3.connect", return_value=connection):
            self.assertEqual(search(self.config, "单"), [])

        sql = " ".join(statement for statement, _params in connection.executions)
        params = [value for _statement, values in connection.executions for value in values]
        self.assertIn("LIKE '%' || ? || '%'", sql)
        self.assertNotIn("MATCH", sql.upper())
        self.assertIn("单", params)
        self.assertNotIn("单", sql)

    def test_like_wildcards_are_escaped(self) -> None:
        self._build(
            [
                ("literal.md", "percent %_ marker\n"),
                ("other.md", "percent xy marker\n"),
            ]
        )

        self.assertEqual([hit.path for hit in search(self.config, "%_")], ["literal.md"])

    def test_user_inputs_are_bound_without_sql_interpolation(self) -> None:
        self._build([("README.md", "safe body\n")])
        connection = _RecordingConnection()
        query = "x' OR 1=1 --"

        with mock.patch("okf_index.query.sqlite3.connect", return_value=connection):
            search(self.config, query, type_filter="Guide", tag_filter="safe")

        sql = " ".join(statement for statement, _params in connection.executions)
        params = [value for _statement, values in connection.executions for value in values]
        self.assertNotIn(query, sql)
        self.assertNotIn("Guide", sql)
        self.assertNotIn("safe", sql)
        self.assertIn(query, params)
        self.assertIn("Guide", params)
        self.assertIn("safe", params)

    def test_type_and_tag_filters_apply_and_remain_parameterized(self) -> None:
        self._build(
            [
                (
                    "api.md",
                    _entity(
                        "API-EXAMPLE.md",
                        "shared filter body\n",
                        id_="API-FILTER",
                        title="Filter API",
                        tags=["alpha"],
                    ),
                ),
                (
                    "guide.md",
                    _concept(
                        "Filter Guide",
                        "shared filter body\n",
                        type_="Guide",
                        tags=["alpha"],
                    ),
                ),
                (
                    "other.md",
                    _concept(
                        "Filter Other",
                        "shared filter body\n",
                        type_="Guide",
                        tags=["beta"],
                    ),
                ),
            ]
        )

        type_hits = search(self.config, "shared", type_filter="Guide")
        tag_hits = search(self.config, "shared", tag_filter="alpha")

        self.assertEqual({hit.path for hit in type_hits}, {"guide.md", "other.md"})
        self.assertEqual({hit.path for hit in tag_hits}, {"api.md", "guide.md"})

    def test_entity_hit_exposes_identity_fields(self) -> None:
        entity_path = "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md"
        self._build([(entity_path, _entity("API-EXAMPLE.md", "identity body\n"))])

        hit = search(self.config, "identity")[0]

        self.assertEqual(hit.node_key, "application:%s" % entity_path)
        self.assertEqual(hit.id, "API-EXAMPLE")
        self.assertIsNone(hit.full_id)


if __name__ == "__main__":
    unittest.main()
