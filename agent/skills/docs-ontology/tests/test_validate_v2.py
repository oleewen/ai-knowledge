"""Legacy ABox reader compatibility for nested Profile v2."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS = TESTS_DIR.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from rdflib import RDF  # noqa: E402

from validate import AK, build_abox, flatten_profile  # noqa: E402


class ValidateV2Tests(unittest.TestCase):
    def test_nested_profile_is_flattened_for_legacy_abox(self):
        metadata = {"ontology": {
            "schema_version": 1,
            "full_id": "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE",
            "type": "API Endpoint",
            "title": "示例 API",
            "description": "接口。",
            "tags": ["application", "API"],
            "timestamp": "2026-12-10T00:00:00+08:00",
            "hierarchy": "API",
        }}
        flattened = flatten_profile(metadata)
        self.assertEqual("APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", flattened["full_id"])
        self.assertEqual("API-EXAMPLE", flattened["id"])
        self.assertEqual("application", flattened["perspective"])
        self.assertEqual("application", flattened["layer_scope"])
        self.assertEqual("API", flattened["hierarchy"])

    def test_scoped_ms_and_api_homonyms_keep_distinct_abox_subjects(self):
        def profile(full_id: str, hierarchy: str) -> dict:
            type_name = "Microservice" if hierarchy == "MS" else "API Endpoint"
            return flatten_profile({"ontology": {
                "schema_version": 1,
                "full_id": full_id,
                "type": type_name,
                "title": full_id,
                "description": "已核实。",
                "tags": ["application", hierarchy],
                "timestamp": "2026-12-10T00:00:00+08:00",
                "hierarchy": hierarchy,
            }})

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            entities = []
            for app in ("APP-A", "APP-B"):
                ms_path = root / app / "MS-Q.md"
                api_path = root / app / "API-Q.md"
                ms_path.parent.mkdir(parents=True, exist_ok=True)
                ms_path.write_text(
                    f"---\nontology:\n  full_id: {app}/MS-Q\n---\n"
                    f"## 关系\n\n- implements_to: {app}\n",
                    encoding="utf-8",
                )
                api_path.write_text(
                    f"---\nontology:\n  full_id: {app}/MS-Q/API-Q\n---\n"
                    f"## 关系\n\n- implements_to: {app}/MS-Q\n",
                    encoding="utf-8",
                )
                entities.append((ms_path, profile(f"{app}/MS-Q", "MS")))
                entities.append((api_path, profile(f"{app}/MS-Q/API-Q", "API")))

            graph = build_abox(entities, "application")

        self.assertEqual(
            {AK["APP-A/MS-Q"], AK["APP-B/MS-Q"]},
            set(graph.subjects(RDF.type, AK.MS)),
        )
        self.assertEqual(
            {AK["APP-A/MS-Q/API-Q"], AK["APP-B/MS-Q/API-Q"]},
            set(graph.subjects(RDF.type, AK.API)),
        )
        self.assertIn(
            (AK["APP-A/MS-Q/API-Q"], AK.implements_to, AK["APP-A/MS-Q"]),
            graph,
        )
        self.assertIn(
            (AK["APP-B/MS-Q/API-Q"], AK.implements_to, AK["APP-B/MS-Q"]),
            graph,
        )

    def test_concrete_bsd_level_is_flattened_for_legacy_shape(self):
        metadata = {"ontology": {
            "schema_version": 1,
            "full_id": "BSD-EXAMPLE-L2",
            "type": "Business Subdomain",
            "title": "示例二级业务子域",
            "description": "子域。",
            "tags": ["business", "BSD-L2"],
            "timestamp": "2026-12-10T00:00:00+08:00",
            "hierarchy": "BSD-L2",
        }}
        flattened = flatten_profile(metadata)
        self.assertEqual("BSD-L2", flattened["hierarchy"])
        self.assertEqual(2, flattened["level"])
        self.assertEqual("solution", flattened["layer_scope"])


if __name__ == "__main__":
    unittest.main()
