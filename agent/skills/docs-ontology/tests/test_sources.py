"""Strict FTS source scanning contract tests."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.source import scan_sections


class SourceScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.doc_root = self.root / "company"
        self.knowledge_root = self.doc_root / "knowledge"
        self.knowledge_root.mkdir(parents=True)
        self.config = {
            "repo_root": self.root,
            "doc_root": self.doc_root,
            "knowledge_root": self.knowledge_root,
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_fts_whitelist_includes_knowledge_design_and_index_guide(self) -> None:
        self._write("company/knowledge/a.md", "# A\n\nbody\n")
        self._write("company/DESIGN.md", "# Design\n\nbody\n")
        self._write("company/INDEX-GUIDE.md", "# Index\n\nbody\n")

        sections = scan_sections(self.config)
        paths = {section.path for section in sections}
        self.assertEqual(
            paths,
            {
                "company/knowledge/a.md",
                "company/DESIGN.md",
                "company/INDEX-GUIDE.md",
            },
        )
        for section in sections:
            self.assertEqual(len(section.file_hash), 64)
            self.assertEqual(len(section.line_hash), 64)
            self.assertEqual(len(section.source_hash), 64)

    def test_fts_excludes_readme_agents_todo_and_hidden(self) -> None:
        self._write("company/knowledge/a.md", "# A\n\nbody\n")
        self._write("company/knowledge/README.md", "# Readme\n\nbody\n")
        self._write("company/README.md", "# Readme\n\nbody\n")
        self._write("company/AGENTS.md", "# Agents\n\nbody\n")
        self._write("company/TODO-LIST.md", "# Todo\n\nbody\n")
        self._write("company/.hidden/secret.md", "# Secret\n\nbody\n")
        self._write("company/knowledge/.hidden.md", "# Secret\n\nbody\n")

        outside = self.root / "outside.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        symlink = self.doc_root / "knowledge" / "linked.md"
        try:
            os.symlink(outside, symlink)
        except (OSError, NotImplementedError):
            pass

        outside_dir = self.root / "outside-dir"
        outside_dir.mkdir()
        (outside_dir / "linked-dir.md").write_text("# Linked dir\n", encoding="utf-8")
        linked_dir = self.doc_root / "knowledge" / "linked-dir"
        try:
            os.symlink(outside_dir, linked_dir, target_is_directory=True)
        except (OSError, NotImplementedError):
            pass

        sections = scan_sections(self.config)
        self.assertEqual({section.path for section in sections}, {"company/knowledge/a.md"})


if __name__ == "__main__":
    unittest.main()
