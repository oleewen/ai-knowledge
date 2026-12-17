"""Shared relationship rules must derive BSD layers from schema.json."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
TOOLS = ROOT / "agent/dev/tooling/tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from knowledge_validation import relations  # noqa: E402


class RelationsSchemaTests(unittest.TestCase):
    def test_bsd_layer_mapping_comes_from_schema_loader(self):
        mapping = {"company": "BSD9", "solution": "BSD8", "system": "BSD7"}
        with mock.patch.object(relations, "load_scope_to_bsd_kind", return_value=mapping):
            relations.reset_bsd_rules()
            self.assertEqual(relations.kind("BSD-EXAMPLE", {"BSD-EXAMPLE": "system"}), "BSD7")
        relations.reset_bsd_rules()


if __name__ == "__main__":
    unittest.main()
