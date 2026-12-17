"""A persisted build must validate every SHACL perspective, never one slice."""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[3]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
for path in (str(SCRIPTS_DIR), str(REPO_ROOT / "agent/dev/tooling/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology import pipeline  # noqa: E402
from ontology.schema import load_schema  # noqa: E402

FIXTURE = TESTS_DIR / "fixtures/business-relations"
SCHEMA_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"

SECOND_DOMAIN = """---
ontology:
  id: BD-FIXTURE-02
  type: Business Domain
  title: Second Fixture Domain
  description: Business domain without the required children edge.
  timestamp: "2026-12-01T00:00:00+08:00"
  hierarchy: BD
---
# Second Fixture Domain

Body.

## 关系

## 跨视角

## 详细说明

Body.
"""


def _config(root: Path, db_path: Path) -> dict:
    return {
        "repo_root": root,
        "doc_root": root / "docs",
        "knowledge_root": root / "docs" / "knowledge",
        "schema_path": SCHEMA_PATH,
        "db_path": db_path,
    }


class BuildPerspectiveTests(unittest.TestCase):
    def _fixture_with_violation(self, temp: Path) -> Path:
        root = temp / "fixture"
        shutil.copytree(FIXTURE, root)
        (root / "docs/knowledge/business/BD-FIXTURE-02.md").write_text(SECOND_DOMAIN, encoding="utf-8")
        return root

    def test_build_rejects_a_perspective_slice_the_single_slice_validate_passes(self):
        with tempfile.TemporaryDirectory(prefix="ontology-build-perspective-") as temp:
            temp_root = Path(temp)
            root = self._fixture_with_violation(temp_root)
            config = _config(root, temp_root / "db.sqlite3")

            sliced = pipeline.validate_direct({**config, "perspective": "data"})
            self.assertEqual(sliced.status.value, "PASS", sliced.messages)

            built = pipeline.build_database({**config, "perspective": "data"})
            self.assertEqual(built.report.status.value, "FAIL", built.report.messages)
            self.assertIn("build.perspective: all", built.report.messages)
            self.assertFalse((temp_root / "db.sqlite3").exists())

    def test_build_never_applies_a_perspective_slice(self):
        with tempfile.TemporaryDirectory(prefix="ontology-build-slice-") as temp:
            temp_root = Path(temp)
            config = _config(FIXTURE, temp_root / "db.sqlite3")
            with mock.patch(
                "ontology.graph.apply_perspective",
                side_effect=AssertionError("build must not slice one perspective"),
            ):
                result = pipeline.build_database({**config, "perspective": "data"})
            self.assertEqual(result.report.status.value, "PASS", result.report.messages)

            schema = load_schema(SCHEMA_PATH)
            shapes = result.graph_bundle.shapes
            targets = {str(obj) for _s, _p, obj in shapes.triples((None, None, None)) if str(_p).endswith("targetClass")}
            from rdflib import Namespace

            ak = Namespace(schema["namespace"]["ontology"])
            expected = {str(ak[hierarchy]) for hierarchy in schema["profiles"]["entity"]["hierarchy_fields"]}
            self.assertTrue(expected <= targets, sorted(expected - targets))

    def test_build_ignores_the_requested_perspective_and_reports_it(self):
        with tempfile.TemporaryDirectory(prefix="ontology-build-note-") as temp:
            temp_root = Path(temp)
            result = pipeline.build_database({**_config(FIXTURE, temp_root / "db.sqlite3"), "perspective": "business"})
            self.assertIn("build.perspective: 忽略请求的单视角切片 business", result.report.messages)


if __name__ == "__main__":
    unittest.main()
