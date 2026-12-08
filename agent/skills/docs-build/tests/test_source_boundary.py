#!/usr/bin/env python3
"""回归：原始资料只能经 extract/archive 进入 knowledge，build 只消费 knowledge。"""
from __future__ import annotations

from pathlib import Path
import unittest

SKILLS = Path(__file__).resolve().parents[2]


def read(*parts: str) -> str:
    return (SKILLS.joinpath(*parts)).read_text(encoding="utf-8")


class SourceBoundaryTest(unittest.TestCase):
    def test_docs_build_only_consumes_archived_knowledge(self) -> None:
        text = "\n".join(
            read("docs-build", rel)
            for rel in (
                "SKILL.md",
                "references/core-concepts.md",
                "references/workflow.md",
                "references/gates.md",
                "references/extraction-rules.md",
                "references/anti-patterns.md",
            )
        )
        self.assertIn("只基于 `{DOC_DIR}/knowledge/**`", text)
        self.assertIn("未归档的 `knowledge/overview/**`", text)
        self.assertIn("docs-extract", text)
        self.assertIn("docs-archive", text)
        self.assertNotIn("从已核实资料构建或同步五视角知识实体", text)

    def test_raw_source_directories_are_routed_upstream(self) -> None:
        build = read("docs-build", "references", "anti-patterns.md")
        for name in ("solutions", "ideas", "analysis", "features", "requirements"):
            with self.subTest(name=name):
                self.assertIn(name, build)
        self.assertIn("docs-extract", build)
        self.assertIn("docs-archive", build)

    def test_extract_and_archive_publish_the_pipeline_boundary(self) -> None:
        extract = "\n".join(
            read("docs-extract", rel) for rel in ("SKILL.md", "references/workflow.md")
        )
        archive = "\n".join(
            read("docs-archive", rel) for rel in ("SKILL.md", "references/workflow.md")
        )
        for name in ("solutions", "ideas", "analysis", "features", "requirements"):
            with self.subTest(skill="docs-extract", name=name):
                self.assertIn(name, extract)
        self.assertIn("原始资料目录", archive)
        self.assertIn("docs-extract", archive)
        self.assertIn("overview", archive)


if __name__ == "__main__":
    unittest.main()
