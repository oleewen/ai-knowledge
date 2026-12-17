"""Phase 5 hard rename contract."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for item in (str(SCRIPTS_DIR), str(REPO_ROOT / "agent/dev/tooling/tools")):
    if item not in sys.path:
        sys.path.insert(0, item)

from ontology.schema import load_schema  # noqa: E402
from knowledge_validation.ontology_profile import parse_ontology_profile  # noqa: E402

SCHEMA = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"


class RenameContractTests(unittest.TestCase):
    def test_current_profile_uses_id_and_version(self):
        metadata = {"ontology": {
            "version": 1,
            "id": "APP-A/MS-A/API-A",
            "type": "API Endpoint",
            "title": "A",
            "description": "A",
            "timestamp": "2026-12-10T10:00:00+08:00",
            "hierarchy": "API",
        }}
        profile = parse_ontology_profile(metadata)
        self.assertEqual(profile.id, "APP-A/MS-A/API-A")
        self.assertEqual(profile.version, 1)

    def test_old_keys_fail_with_rewrite_guidance(self):
        for key, value in (("full_id", "APP-A/MS-A/API-A"), ("schema_version", 1)):
            with self.subTest(key=key):
                metadata = {"ontology": {
                    "version": 1,
                    "id": "APP-A/MS-A/API-A",
                    "type": "API Endpoint",
                    "title": "A",
                    "description": "A",
                    "timestamp": "2026-12-10T10:00:00+08:00",
                    "hierarchy": "API",
                    key: value,
                }}
                with self.assertRaises(ValueError) as caught:
                    parse_ontology_profile(metadata)
                self.assertIn("请改写为 id/version", str(caught.exception))

    def test_old_schema_top_level_key_fails(self):
        data = json.loads(SCHEMA.read_text(encoding="utf-8"))
        data["schema_version"] = data.pop("version")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schema.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            (path.parent / "schema.schema.json").write_bytes((REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.schema.json").read_bytes())
            with self.assertRaises(ValueError):
                load_schema(path)


if __name__ == "__main__":
    unittest.main()
