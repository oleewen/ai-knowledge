"""Profile v2 parsing, validation, and rendering contracts."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (
    str(REPO_ROOT / "agent/scripts/tools"),
    str(REPO_ROOT / "agent/skills/docs-okf/scripts"),
    str(SCRIPTS_DIR),
    str(TESTS_DIR),
):
    if path not in sys.path:
        sys.path.insert(0, path)

from knowledge_validation import frontmatter  # noqa: E402
from knowledge_validation.ontology_profile import (  # noqa: E402
    OntologyProfile,
    parse_ontology_profile,
    render_ontology_profile,
)
import okf_lib  # noqa: E402


def metadata(**overrides):
    values = {
        "full_id": "VC-EXAMPLE",
        "type": "Value Chain",
        "title": "示例价值链",
        "description": "已核实定义",
        "timestamp": "2026-12-10T10:00:00+08:00",
        "hierarchy": "VC",
    }
    values.update(overrides)
    return {"ontology": values}


class ProfileV2Tests(unittest.TestCase):
    def test_six_required_fields_pass(self):
        profile = parse_ontology_profile(metadata())
        self.assertIsInstance(profile, OntologyProfile)
        self.assertEqual(profile.full_id, "VC-EXAMPLE")
        self.assertEqual(profile.type, "Value Chain")
        self.assertEqual(profile.title, "示例价值链")
        self.assertEqual(profile.description, "已核实定义")
        self.assertEqual(profile.timestamp, "2026-12-10T10:00:00+08:00")
        self.assertEqual(profile.hierarchy, "VC")
        self.assertIsNone(profile.schema_version)
        self.assertEqual(profile.tags, [])
        for field in ("full_id", "type", "title", "description", "timestamp", "hierarchy"):
            with self.subTest(field=field):
                value = metadata()
                del value["ontology"][field]
                with self.assertRaises(ValueError):
                    parse_ontology_profile(value)

    def test_description_empty_null_and_wrong_type_fail(self):
        for value in ("", None, 3):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_ontology_profile(metadata(description=value))

    def test_tags_default_and_string_list(self):
        self.assertEqual(parse_ontology_profile(metadata()).tags, [])
        with self.assertRaises(ValueError):
            parse_ontology_profile(metadata(tags=None))
        self.assertEqual(
            parse_ontology_profile(metadata(tags=["business", "VC"])).tags,
            ["business", "VC"],
        )
        for value in ("business,VC", [1], [None]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_ontology_profile(metadata(tags=value))

    def test_schema_version_absence_defaults_but_present_null_fails(self):
        self.assertIsNone(parse_ontology_profile(metadata()).schema_version)
        with self.assertRaises(ValueError):
            parse_ontology_profile(metadata(schema_version=None))

    def test_z_timestamp_is_python39_compatible(self):
        profile = parse_ontology_profile(metadata(timestamp="2026-12-10T10:00:00Z"))
        self.assertEqual(profile.timestamp, "2026-12-10T10:00:00Z")
        self.assertEqual(okf_lib.parse_iso8601(profile.timestamp).isoformat(), "2026-12-10T10:00:00+00:00")

    def test_bsd_l1_l2_l3_pass(self):
        for hierarchy in ("BSD-L1", "BSD-L2", "BSD-L3"):
            with self.subTest(hierarchy=hierarchy):
                profile = parse_ontology_profile(metadata(
                    full_id=f"BSD-EXAMPLE-{hierarchy[-2:]}",
                    type="Business Subdomain",
                    hierarchy=hierarchy,
                ))
                self.assertEqual(profile.hierarchy, hierarchy)
                self.assertEqual(profile.type, "Business Subdomain")

    def test_bsd_and_level_fail(self):
        with self.assertRaises(ValueError):
            parse_ontology_profile(metadata(type="Business Subdomain", hierarchy="BSD"))
        with self.assertRaises(ValueError):
            parse_ontology_profile(metadata(level=1))

    def test_v2_id_is_forbidden_but_legacy_dual_read_passes(self):
        with self.assertRaises(ValueError):
            parse_ontology_profile(metadata(id="VC-EXAMPLE"))
        legacy = {
            "type": "Value Chain",
            "title": "示例价值链",
            "description": "已核实定义",
            "tags": ["business", "VC"],
            "timestamp": "2026-12-10T10:00:00+08:00",
            "id": "VC-EXAMPLE",
            "perspective": "business",
            "hierarchy": "VC",
            "layer_scope": "company",
        }
        with self.assertRaises(ValueError):
            parse_ontology_profile(legacy)
        profile = parse_ontology_profile(legacy, allow_legacy=True)
        self.assertEqual(profile.full_id, "VC-EXAMPLE")
        self.assertTrue(profile.legacy)

    def test_strict_nested_frontmatter_round_trip(self):
        block = """---
ontology:
  schema_version: 1
  full_id: APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE
  type: API Endpoint
  title: 示例接口
  description: 已核实定义
  tags: [application, API]
  timestamp: "2026-12-10T10:00:00Z"
  hierarchy: API
---
# 示例接口
"""
        parsed = frontmatter.parse(frontmatter.FRONTMATTER_RE.match(block)[1])
        profile = parse_ontology_profile(parsed)
        self.assertEqual(profile.schema_version, 1)
        self.assertEqual(profile.tags, ["application", "API"])
        self.assertEqual(parse_ontology_profile(frontmatter.parse(render_ontology_profile(profile).split("---", 2)[1])), profile)

    def test_nested_frontmatter_rejects_ambiguous_constructs(self):
        bad_blocks = (
            "ontology:\n  full_id: [VC-EXAMPLE\n",
            "ontology:\n  full_id: &id VC-EXAMPLE\n",
            "ontology:\n  description: |\n    text\n",
            "ontology:\n  nested:\n    full_id: VC-EXAMPLE\n",
            "ontology:\n  full_id: VC-EXAMPLE\n  full_id: VC-OTHER\n",
            "ontology:\n    full_id: VC-EXAMPLE\n",
        )
        for block in bad_blocks:
            with self.subTest(block=block), self.assertRaises(ValueError):
                frontmatter.parse(block)

    def test_docs_okf_reader_flattens_profile_v2_for_legacy_consumers(self):
        text = """---
ontology:
  full_id: APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE
  type: API Endpoint
  title: 示例接口
  description: 已核实定义
  tags: [application, API]
  timestamp: "2026-12-10T10:00:00+08:00"
  hierarchy: API
---
# 示例接口
"""
        meta, body = okf_lib.parse_frontmatter(text)
        self.assertEqual(meta["full_id"], "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE")
        self.assertEqual(meta["id"], "API-EXAMPLE")
        self.assertEqual(meta["perspective"], "application")
        self.assertEqual(meta["hierarchy"], "API")
        self.assertEqual(meta["layer_scope"], "application")
        self.assertEqual(meta["ontology"]["full_id"], meta["full_id"])
        self.assertTrue(body.startswith("# 示例接口"))

    def test_naive_timestamp_fails(self):
        for value in ("2026-12-10T10:00:00", "2026-12-10"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_ontology_profile(metadata(timestamp=value))


class ProfileSchemaV2ContractTests(unittest.TestCase):
    """v2 schema.json 的 Profile 结构契约（属性定义归 properties.*）。"""

    @classmethod
    def setUpClass(cls):
        schema_path = REPO_ROOT / "agent/ontology/schema.json"
        cls.schema = json.loads(schema_path.read_text(encoding="utf-8"))

    def test_metadata_fields_absent(self):
        self.assertNotIn("metadata_fields", self.schema["profiles"]["entity"])

    def test_fields_use_meta_relations_groups(self):
        fields = self.schema["profiles"]["entity"]["fields"]
        self.assertEqual(set(fields), {"meta", "relations"})
        self.assertIsInstance(fields["meta"], list)
        self.assertIsInstance(fields["relations"], list)
        self.assertTrue(fields["meta"])

    def test_fields_relations_exclude_finance_only_relation(self):
        relations = self.schema["profiles"]["entity"]["fields"]["relations"]
        self.assertNotIn("settles_to", relations)
        self.assertEqual(
            sorted(relations),
            ["depends_to", "implements_to", "maps_to", "parent", "supports_to", "uses_to"],
        )

    def test_hierarchy_fields_preserved(self):
        hierarchy_fields = self.schema["profiles"]["entity"]["hierarchy_fields"]
        self.assertIsInstance(hierarchy_fields, dict)
        self.assertIn("VC", hierarchy_fields)


if __name__ == "__main__":
    unittest.main()
