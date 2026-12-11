"""Scan and document-classification tests for okf-index."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.config import IndexConfig  # noqa: E402
from okf_index.scan import NINE_FIELDS, parse_frontmatter, scan_documents  # noqa: E402
from okf_index.db import build_index  # noqa: E402

ENTITY_FM = (
    "---\n"
    "type: API Endpoint\n"
    "title: 示例 API：创建\n"
    "description: 接口端点。\n"
    "tags: [application, API]\n"
    "timestamp: \"2026-06-21T08:00:00+08:00\"\n"
    "id: API-EXAMPLE\n"
    "perspective: application\n"
    "hierarchy: API\n"
    "layer_scope: application\n"
    "---\n"
    "# 示例 API：创建\n"
)


def _config(doc_root: Path) -> IndexConfig:
    return IndexConfig(
        repo=doc_root.parent,
        doc_root=doc_root.parent,
        knowledge_root=doc_root,
        layer="application",
        knowledge_type="application",
        agent_tree=Path("/tmp/okf-index-unused-agents"),
        index_dir=doc_root / ".knowledge-index",
        index_db=doc_root / ".knowledge-index" / "knowledge.sqlite3",
        config_path=doc_root.parent / ".docsconfig",
    )


class ScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.doc_root = Path(self._tmp.name) / "application"
        self.doc_root.mkdir()
        self._write_fixture()
        self.config = _config(self.doc_root)
        self.docs = {d.path: d for d in scan_documents(self.config)}

    def _write_fixture(self) -> None:
        r = self.doc_root
        (r / "README.md").write_text("# README\n", encoding="utf-8")
        (r / "TODO-LIST.md").write_text("# TODO-LIST\n", encoding="utf-8")
        (r / "chapter.md").write_text(
            "---\ntype: Architecture Chapter\ntitle: 接口管理\ntags: [architecture]\n---\n# 接口管理\n",
            encoding="utf-8",
        )
        (r / "bad.md").write_text(
            "---\ntype: application\ntags: [application\n---\nbody\n", encoding="utf-8"
        )
        (r / "unclosed.md").write_text(
            "---\ntype: application\ntitle: 未闭合\nbody\n", encoding="utf-8"
        )
        (r / ".hidden.md").write_text("# hidden\n", encoding="utf-8")

        sd = r / "requirements" / "REQUIREMENT-EXAMPLE" / "MVP-1"
        sd.mkdir(parents=True)
        (sd / "DSD-EXAMPLE-1.md").write_text(
            "---\ntype: DSD\ntitle: 示例 DSD\nid: DSD-EXAMPLE-1\ntags: [example]\n---\n# 示例 DSD\n",
            encoding="utf-8",
        )

        entity = r / "knowledge" / "application" / "MS-EXAMPLE"
        entity.mkdir(parents=True)
        (entity / "API-EXAMPLE.md").write_text(ENTITY_FM, encoding="utf-8")

        chapter_dir = r / "knowledge" / "application" / "chapters"
        chapter_dir.mkdir(parents=True)
        (chapter_dir / "chapter2.md").write_text(
            "---\ntype: Architecture Chapter\ntitle: x\n---\n# x\n", encoding="utf-8"
        )

        ki = r / ".knowledge-index"
        ki.mkdir()
        (ki / "skip.md").write_text("# skip\n", encoding="utf-8")

        os.symlink(r / "README.md", r / "link.md")

    def test_nine_fields_constant(self) -> None:
        self.assertEqual(
            ("type", "title", "description", "tags", "timestamp", "id",
             "perspective", "hierarchy", "layer_scope"),
            NINE_FIELDS,
        )

    def test_scans_md_except_hidden_symlink_and_index(self) -> None:
        paths = set(self.docs.keys())
        for expected in (
            "README.md",
            "TODO-LIST.md",
            "chapter.md",
            "bad.md",
            "requirements/REQUIREMENT-EXAMPLE/MVP-1/DSD-EXAMPLE-1.md",
            "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md",
            "knowledge/application/chapters/chapter2.md",
        ):
            self.assertIn(expected, paths)
        for excluded in (".hidden.md", ".knowledge-index/skip.md", "link.md"):
            self.assertNotIn(excluded, paths)

    def test_entity_classification(self) -> None:
        doc = self.docs["knowledge/application/MS-EXAMPLE/API-EXAMPLE.md"]
        self.assertEqual(doc.kind, "entity")
        self.assertTrue(doc.is_entity)
        self.assertTrue(doc.is_concept)
        self.assertEqual(doc.type, "API Endpoint")
        self.assertEqual(doc.title, "示例 API：创建")
        self.assertEqual(doc.tags, ["application", "API"])
        self.assertEqual(doc.timestamp, "2026-06-21T08:00:00+08:00")

    def _write_v2_ms(self, path: str, tags_line: str) -> None:
        target = self.doc_root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "---\nontology:\n"
            "  schema_version: 1\n"
            "  full_id: APP-V2/MS-V2\n"
            "  type: Microservice\n"
            "  title: V2 微服务\n"
            "  description: 示例。\n"
            f"{tags_line}"
            '  timestamp: "2026-12-10T00:00:00+08:00"\n'
            "  hierarchy: MS\n"
            "---\n# V2 微服务\n",
            encoding="utf-8",
        )

    def test_v2_entity_with_omitted_tags_is_entity(self) -> None:
        path = "knowledge/application/MS-V2/MS-V2.md"
        self._write_v2_ms(path, "")
        doc = {item.path: item for item in scan_documents(self.config)}[path]
        self.assertEqual("entity", doc.kind)
        self.assertTrue(doc.is_entity)
        self.assertEqual(["application", "MS"], doc.tags)

    def test_v2_entity_with_empty_tags_is_entity(self) -> None:
        path = "knowledge/application/MS-EMPTY/MS-EMPTY.md"
        self._write_v2_ms(path, "  tags: []\n")
        doc = {item.path: item for item in scan_documents(self.config)}[path]
        self.assertEqual("entity", doc.kind)
        self.assertTrue(doc.is_entity)
        self.assertEqual(["application", "MS"], doc.tags)

    def test_doc_concept_classification(self) -> None:
        doc = self.docs["chapter.md"]
        self.assertEqual(doc.kind, "doc-concept")
        self.assertTrue(doc.is_concept)
        self.assertFalse(doc.is_entity)

    def test_knowledge_file_without_nine_fields_is_doc_concept(self) -> None:
        doc = self.docs["knowledge/application/chapters/chapter2.md"]
        self.assertEqual(doc.kind, "doc-concept")
        self.assertFalse(doc.is_entity)

    def test_no_type_is_nonconcept(self) -> None:
        doc = self.docs["README.md"]
        self.assertEqual(doc.kind, "nonconcept")
        self.assertFalse(doc.is_concept)
        self.assertFalse(doc.is_entity)
        self.assertIsNone(doc.type)

    def test_invalid_yaml_is_nonconcept_with_warning(self) -> None:
        doc = self.docs["bad.md"]
        self.assertEqual(doc.kind, "nonconcept")
        self.assertFalse(doc.is_concept)
        self.assertFalse(doc.is_entity)
        result = build_index(self.config, list(self.docs.values()))
        self.assertTrue(any("bad.md" in w for w in result.warnings))

    def test_unclosed_frontmatter_is_nonconcept_with_warning(self) -> None:
        doc = self.docs["unclosed.md"]
        self.assertEqual(doc.kind, "nonconcept")
        self.assertFalse(doc.is_concept)
        self.assertEqual(doc.body, doc.raw)
        result = build_index(self.config, list(self.docs.values()))
        self.assertTrue(any("unclosed.md" in w for w in result.warnings))

    def test_duplicate_frontmatter_key_is_rejected(self) -> None:
        raw = "---\ntype: application\ntype: system\n---\n# body\n"
        meta, _body, warning = parse_frontmatter(raw)
        self.assertEqual(meta, {})
        self.assertIsNotNone(warning)
        self.assertIn("重复 YAML 字段", warning)

    def test_nested_duplicate_frontmatter_key_is_rejected(self) -> None:
        raw = (
            "---\ntype: application\n"
            "resource:\n  repository: one\n  repository: two\n---\n# body\n"
        )
        meta, _body, warning = parse_frontmatter(raw)
        self.assertEqual(meta, {})
        self.assertIsNotNone(warning)
        self.assertIn("重复 YAML 字段", warning)

    def test_yaml_mapping_and_nested_list_are_supported(self) -> None:
        raw = (
            "---\ntype: API Endpoint\n"
            "resource:\n  repository: example\n  labels:\n    - api\n    - read\n"
            "---\n# body\n"
        )
        meta, body, warning = parse_frontmatter(raw)
        self.assertIsNone(warning)
        self.assertEqual(meta["resource"], {"repository": "example", "labels": ["api", "read"]})
        self.assertEqual(body, "# body\n")

    def test_todo_and_sdd_are_indexed_not_entities(self) -> None:
        todo = self.docs["TODO-LIST.md"]
        self.assertFalse(todo.is_entity)
        sdd = self.docs["requirements/REQUIREMENT-EXAMPLE/MVP-1/DSD-EXAMPLE-1.md"]
        self.assertFalse(sdd.is_entity)
        self.assertTrue(sdd.is_concept)

    def test_document_fields_populated(self) -> None:
        readme = self.docs["README.md"]
        self.assertEqual(readme.path, "README.md")
        self.assertEqual(readme.layer, "application")
        self.assertEqual(readme.body, "# README\n")
        self.assertEqual(readme.raw, "# README\n")
        self.assertEqual(len(readme.content_hash), 64)
        self.assertGreater(readme.mtime_ns, 0)

        entity = self.docs["knowledge/application/MS-EXAMPLE/API-EXAMPLE.md"]
        self.assertNotIn("---", entity.body)
        self.assertIn("# 示例 API：创建", entity.body)
        self.assertIn("type:", entity.raw)


if __name__ == "__main__":
    unittest.main()
